"""
Verification cog — links Discord accounts to Roblox via profile description check.

/verify <username>  — DMs a code + a Done button; user adds the code to their
                      Roblox description, then clicks Done. Bot checks and
                      applies Verified role + nickname.
/unverify           — Removes Verified role, gives Unverified role, resets nickname.
"""

import asyncio
import random
import logging

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

log = logging.getLogger(__name__)

# key: discord user id
# value: {roblox_username, roblox_id, code, guild_id, task}
_pending: dict[int, dict] = {}

VERIFY_TIMEOUT = 300  # 5 minutes

ADJECTIVES = [
    "pink", "blue", "fluffy", "golden", "silver", "tiny", "giant",
    "sparkly", "rainbow", "fuzzy", "crimson", "emerald", "cosmic",
    "ancient", "electric", "frozen", "blazing", "haunted", "neon", "rusty",
]
NOUNS = [
    "horses", "dragons", "robots", "penguins", "dolphins", "unicorns",
    "pandas", "foxes", "owls", "cats", "sharks", "wolves", "eagles",
    "tigers", "bears", "ghosts", "wizards", "knights", "pirates", "ninjas",
]
VERBS = ["like", "love", "enjoy", "adore", "prefer", "fancy"]


def _generate_code() -> str:
    return f"I {random.choice(VERBS)} {random.choice(ADJECTIVES)} {random.choice(NOUNS)}"


# ── Roblox API helpers ────────────────────────────────────────────────────────

async def _roblox_get_user(username: str) -> dict | None:
    async with aiohttp.ClientSession() as session:
        async with session.post(
            "https://users.roblox.com/v1/usernames/users",
            json={"usernames": [username], "excludeBannedUsers": False},
            headers={"Accept": "application/json"},
        ) as r:
            if r.status != 200:
                return None
            data = await r.json()
            users = data.get("data", [])
            return users[0] if users else None


async def _roblox_get_description(user_id: int) -> str | None:
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"https://users.roblox.com/v1/users/{user_id}",
            headers={"Accept": "application/json"},
        ) as r:
            if r.status != 200:
                return None
            data = await r.json()
            return data.get("description", "")


async def _try_set_nick(member: discord.Member, nick: str | None, reason: str) -> str | None:
    """Try to change a member's nickname. Returns a warning string on failure, None on success."""
    try:
        await member.edit(nick=nick, reason=reason)
        return None
    except discord.Forbidden:
        if member.guild.owner_id == member.id:
            return "Cannot change the server owner's nickname (Discord does not allow this for any bot)."
        return (
            "Could not change nickname — make sure the bot's role is positioned **above yours** "
            "in Server Settings → Roles."
        )
    except discord.HTTPException as e:
        return f"Nickname change failed: {e}"


# ── Done button ───────────────────────────────────────────────────────────────

class DoneView(discord.ui.View):
    def __init__(self, bot: commands.Bot, user_id: int) -> None:
        super().__init__(timeout=VERIFY_TIMEOUT)
        self.bot = bot
        self.user_id = user_id

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True
        self.stop()

    @discord.ui.button(label="Done", style=discord.ButtonStyle.success, emoji="✅")
    async def done_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        # Only the right user can press this
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This button isn't for you.", ephemeral=True)
            return

        # Code expired or already used
        if self.user_id not in _pending:
            embed = discord.Embed(
                title="⏰ Code Expired",
                description=(
                    "Your verification code has expired or was already used.\n"
                    "Run `/verify` again in the server to get a new code."
                ),
                color=discord.Color.red(),
            )
            await interaction.response.edit_message(embed=embed, view=None)
            self.stop()
            return

        pending = _pending[self.user_id]

        # Defer so the Roblox API call has time — this removes the need for a
        # "Checking…" intermediate message; Discord shows a brief loading state on
        # the button instead, then we edit directly to the final result.
        await interaction.response.defer()

        description = await _roblox_get_description(pending["roblox_id"])

        if description is None or pending["code"] not in description:
            fail_embed = discord.Embed(
                title="❌ Verification Failed",
                description=(
                    "The verification text was **not found** in your Roblox profile description.\n\n"
                    f"Make sure your description contains exactly:\n```{pending['code']}```\n"
                    "Once you've added it, click **Done** again."
                ),
                color=discord.Color.red(),
            )
            await interaction.edit_original_response(embed=fail_embed, view=self)
            return

        # ── Success ──────────────────────────────────────────────────────────
        pending["task"].cancel()
        _pending.pop(self.user_id, None)
        self.stop()

        guild = self.bot.get_guild(pending["guild_id"])
        member = guild.get_member(self.user_id) if guild else None
        roblox_username = pending["roblox_username"]
        warnings = []

        if member:
            # Remove Unverified role
            unverified_role = discord.utils.get(guild.roles, name="Unverified")
            if unverified_role and unverified_role in member.roles:
                try:
                    await member.remove_roles(unverified_role, reason="Verified via /verify")
                except discord.Forbidden:
                    warnings.append("Could not remove the **Unverified** role (bot missing permissions).")

            # Add Verified role
            verified_role = discord.utils.get(guild.roles, name="Verified")
            if verified_role:
                try:
                    await member.add_roles(verified_role, reason="Verified via /verify")
                except discord.Forbidden:
                    warnings.append("Could not add the **Verified** role (bot missing permissions).")
            else:
                warnings.append(
                    "The **Verified** role doesn't exist. Ask an admin to create a role named exactly `Verified`."
                )

            # Set nickname to Roblox username
            nick_err = await _try_set_nick(member, roblox_username, "Verified via /verify")
            if nick_err:
                warnings.append(nick_err)
        else:
            warnings.append("Could not find you in the server — try re-joining.")

        success_embed = discord.Embed(
            title="✅ Verified!",
            description=(
                f"You've been verified as **{roblox_username}** on Roblox!\n"
                "Your **Verified** role and nickname have been updated."
            ),
            color=discord.Color.green(),
        )
        if warnings:
            success_embed.add_field(name="⚠️ Warnings", value="\n".join(warnings), inline=False)
        success_embed.set_footer(text="Welcome to the verified members! 🎉")

        # view=None removes the button entirely — verification is complete
        await interaction.edit_original_response(embed=success_embed, view=None)


# ── Unverify confirmation ─────────────────────────────────────────────────────

class UnverifyView(discord.ui.View):
    def __init__(self, member: discord.Member) -> None:
        super().__init__(timeout=60)
        self.member = member

    @discord.ui.button(label="No", style=discord.ButtonStyle.secondary, emoji="✖️")
    async def no_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        embed = discord.Embed(
            title="✅ Cancelled",
            description="Your verification has **not** been removed. Nothing changed.",
            color=discord.Color.green(),
        )
        await interaction.response.edit_message(embed=embed, view=None)
        self.stop()

    @discord.ui.button(label="Yes", style=discord.ButtonStyle.danger, emoji="✔️")
    async def yes_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.defer()

        guild = interaction.guild
        warnings = []

        # Remove Verified role
        verified_role = discord.utils.get(guild.roles, name="Verified")
        if verified_role and verified_role in self.member.roles:
            try:
                await self.member.remove_roles(verified_role, reason="Unverified via /unverify")
            except discord.Forbidden:
                warnings.append("Could not remove the **Verified** role (missing permissions).")

        # Give Unverified role
        unverified_role = discord.utils.get(guild.roles, name="Unverified")
        if unverified_role:
            try:
                await self.member.add_roles(unverified_role, reason="Unverified via /unverify")
            except discord.Forbidden:
                warnings.append("Could not add the **Unverified** role (missing permissions).")
        else:
            warnings.append(
                "The **Unverified** role doesn't exist. Ask an admin to create a role named exactly `Unverified`."
            )

        # Reset nickname to Discord username (nick=None clears it)
        nick_err = await _try_set_nick(self.member, None, "Unverified via /unverify")
        if nick_err:
            warnings.append(nick_err)

        embed = discord.Embed(
            title="🔓 Unverified",
            description=(
                "Your Roblox verification has been removed.\n"
                "▸ **Verified** role removed\n"
                "▸ **Unverified** role added\n"
                "▸ Nickname reset"
            ),
            color=discord.Color.orange(),
        )
        if warnings:
            embed.add_field(name="⚠️ Warnings", value="\n".join(warnings), inline=False)

        await interaction.edit_original_response(embed=embed, view=None)
        self.stop()


# ── Cog ───────────────────────────────────────────────────────────────────────

class Verification(commands.Cog, name="Verification"):
    """Roblox account verification."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="verify",
        description="Link your Discord account to your Roblox account.",
    )
    @app_commands.describe(roblox_username="Your exact Roblox username.")
    @app_commands.guild_only()
    async def verify(
        self, interaction: discord.Interaction, roblox_username: str
    ) -> None:
        # Already verified?
        verified_role = discord.utils.get(interaction.guild.roles, name="Verified")
        if verified_role and verified_role in interaction.user.roles:
            embed = discord.Embed(
                title="✅ Already Verified",
                description="You're already verified! Use `/unverify` if you want to remove it.",
                color=discord.Color.orange(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        # Cancel any existing pending for this user
        if interaction.user.id in _pending:
            old = _pending.pop(interaction.user.id)
            if old.get("task"):
                old["task"].cancel()

        await interaction.response.defer(ephemeral=True)

        roblox_user = await _roblox_get_user(roblox_username)
        if not roblox_user:
            embed = discord.Embed(
                title="❌ User Not Found",
                description=(
                    f"No Roblox account found for **{roblox_username}**.\n"
                    "Double-check the spelling and try again."
                ),
                color=discord.Color.red(),
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        code = _generate_code()

        async def _expire() -> None:
            await asyncio.sleep(VERIFY_TIMEOUT)
            entry = _pending.pop(interaction.user.id, None)
            if entry and entry["code"] == code:
                try:
                    embed = discord.Embed(
                        title="⏰ Verification Expired",
                        description=(
                            "Your verification code has expired.\n"
                            "Run `/verify` again in the server to get a new code."
                        ),
                        color=discord.Color.red(),
                    )
                    await interaction.user.send(embed=embed)
                except discord.Forbidden:
                    pass

        task = asyncio.create_task(_expire())
        _pending[interaction.user.id] = {
            "roblox_username": roblox_user["name"],
            "roblox_id": roblox_user["id"],
            "code": code,
            "guild_id": interaction.guild_id,
            "task": task,
        }

        dm_embed = discord.Embed(
            title="🔐 Roblox Verification",
            color=discord.Color.blurple(),
        )
        dm_embed.description = (
            f"To verify as **{roblox_user['name']}**, add the text below to your "
            f"[Roblox profile description](https://www.roblox.com/users/{roblox_user['id']}/profile):\n\n"
            f"```{code}```\n"
            "Once you've added it, click the **Done** button below.\n\n"
            "⏰ This code expires in **5 minutes**."
        )
        dm_embed.set_footer(text="Do not share this code with anyone.")

        view = DoneView(bot=self.bot, user_id=interaction.user.id)

        try:
            await interaction.user.send(embed=dm_embed, view=view)
        except discord.Forbidden:
            _pending.pop(interaction.user.id, None)
            task.cancel()
            embed = discord.Embed(
                title="❌ Cannot Send DM",
                description=(
                    "I couldn't send you a DM.\n"
                    "Please enable **Allow direct messages from server members** "
                    "in your Privacy Settings and try again."
                ),
                color=discord.Color.red(),
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        confirm_embed = discord.Embed(
            title="📨 Check Your DMs!",
            description=(
                "I sent a verification code to your DMs.\n"
                "Add it to your **Roblox profile description**, then click **Done** in the DM.\n\n"
                "⏰ You have **5 minutes** before it expires."
            ),
            color=discord.Color.blurple(),
        )
        await interaction.followup.send(embed=confirm_embed, ephemeral=True)

    @app_commands.command(name="unverify", description="Remove your Roblox verification.")
    @app_commands.guild_only()
    async def unverify(self, interaction: discord.Interaction) -> None:
        verified_role = discord.utils.get(interaction.guild.roles, name="Verified")
        if not verified_role or verified_role not in interaction.user.roles:
            embed = discord.Embed(
                title="❌ Not Verified",
                description="You are not verified. Use `/verify <username>` to get verified.",
                color=discord.Color.red(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        embed = discord.Embed(
            title="⚠️ Confirm Unverification",
            description=(
                "Are you sure you want to unverify?\n\n"
                "This will:\n"
                "▸ Remove your **Verified** role\n"
                "▸ Give you the **Unverified** role\n"
                "▸ Reset your server nickname"
            ),
            color=discord.Color.orange(),
        )
        view = UnverifyView(member=interaction.user)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Verification(bot))
