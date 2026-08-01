"""
Moderation slash commands — kick, ban, unban, mute, unmute, clear.
"""

import datetime

import discord
from discord import app_commands
from discord.ext import commands


class Moderation(commands.Cog, name="Moderation"):
    """Server moderation tools."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _mod_embed(
        action: str,
        target: discord.Member,
        moderator: discord.Member | discord.User,
        reason: str,
        color: discord.Color = discord.Color.red(),
        extra: str | None = None,
    ) -> discord.Embed:
        embed = discord.Embed(title=action, color=color)
        embed.add_field(name="👤 User", value=f"{target.mention} (`{target}`)", inline=True)
        embed.add_field(name="🛡️ Moderator", value=moderator.mention, inline=True)
        embed.add_field(name="📝 Reason", value=reason or "No reason provided", inline=False)
        if extra:
            embed.add_field(name="ℹ️ Info", value=extra, inline=False)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.set_footer(text=f"User ID: {target.id}")
        return embed

    @staticmethod
    async def _role_check(interaction: discord.Interaction, member: discord.Member) -> bool:
        """Returns False and sends an error embed if the target outranks the invoker."""
        if member.top_role >= interaction.user.top_role:
            embed = discord.Embed(
                title="❌ Action Not Allowed",
                description="You cannot perform this action on someone with an equal or higher role.",
                color=discord.Color.red(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return False
        return True

    # ── /kick ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="kick", description="Kick a member from the server.")
    @app_commands.describe(member="The member to kick.", reason="Reason for the kick.")
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.guild_only()
    async def kick(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided",
    ) -> None:
        if not await self._role_check(interaction, member):
            return
        await member.kick(reason=reason)
        embed = self._mod_embed("🦶 Member Kicked", member, interaction.user, reason)
        await interaction.response.send_message(embed=embed)

    # ── /ban ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="ban", description="Ban a member from the server.")
    @app_commands.describe(member="The member to ban.", reason="Reason for the ban.")
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.guild_only()
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided",
    ) -> None:
        if not await self._role_check(interaction, member):
            return
        await member.ban(reason=reason, delete_message_days=0)
        embed = self._mod_embed("🔨 Member Banned", member, interaction.user, reason)
        await interaction.response.send_message(embed=embed)

    # ── /unban ────────────────────────────────────────────────────────────────

    @app_commands.command(name="unban", description="Unban a user by their ID.")
    @app_commands.describe(user_id="The ID of the user to unban.")
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.guild_only()
    async def unban(self, interaction: discord.Interaction, user_id: str) -> None:
        try:
            uid = int(user_id)
        except ValueError:
            embed = discord.Embed(
                title="❌ Invalid ID",
                description="Please provide a valid numeric user ID.",
                color=discord.Color.red(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        user = discord.Object(id=uid)
        await interaction.guild.unban(user)
        embed = discord.Embed(
            title="✅ User Unbanned",
            description=f"User with ID `{uid}` has been unbanned.",
            color=discord.Color.green(),
        )
        embed.set_footer(text=f"Moderator: {interaction.user}")
        await interaction.response.send_message(embed=embed)

    # ── /mute ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="mute", description="Timeout (mute) a member.")
    @app_commands.describe(
        member="The member to mute.",
        minutes="Duration in minutes (default 10, max 40320).",
        reason="Reason for the mute.",
    )
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def mute(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: int = 10,
        reason: str = "No reason provided",
    ) -> None:
        if not await self._role_check(interaction, member):
            return
        minutes = max(1, min(minutes, 40_320))
        until = discord.utils.utcnow() + datetime.timedelta(minutes=minutes)
        await member.timeout(until, reason=reason)
        embed = self._mod_embed(
            "🔇 Member Muted",
            member,
            interaction.user,
            reason,
            color=discord.Color.orange(),
            extra=f"Duration: **{minutes} minute(s)**\nExpires: {discord.utils.format_dt(until, 'R')}",
        )
        await interaction.response.send_message(embed=embed)

    # ── /unmute ───────────────────────────────────────────────────────────────

    @app_commands.command(name="unmute", description="Remove a timeout from a member.")
    @app_commands.describe(member="The member to unmute.")
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def unmute(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await member.timeout(None)
        embed = discord.Embed(
            title="🔊 Member Unmuted",
            description=f"Removed timeout from {member.mention}.",
            color=discord.Color.green(),
        )
        embed.set_footer(text=f"Moderator: {interaction.user}")
        await interaction.response.send_message(embed=embed)

    # ── /clear ────────────────────────────────────────────────────────────────

    @app_commands.command(name="clear", description="Delete recent messages from this channel.")
    @app_commands.describe(amount="Number of messages to delete (1–100, default 5).")
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def clear(self, interaction: discord.Interaction, amount: int = 5) -> None:
        amount = max(1, min(amount, 100))
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        embed = discord.Embed(
            title="🗑️ Messages Cleared",
            description=f"Deleted **{len(deleted)}** message(s) from {interaction.channel.mention}.",
            color=discord.Color.orange(),
        )
        embed.set_footer(text=f"Moderator: {interaction.user}")
        await interaction.followup.send(embed=embed, ephemeral=True)

    # ── Global error handler for this cog ─────────────────────────────────────

    async def cog_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            perms = ", ".join(f"**{p}**" for p in error.missing_permissions)
            embed = discord.Embed(
                title="❌ Missing Permissions",
                description=f"You need the {perms} permission(s) to use this command.",
                color=discord.Color.red(),
            )
        elif isinstance(error, app_commands.CommandOnCooldown):
            embed = discord.Embed(
                title="⏳ Cooldown",
                description=f"Try again in **{error.retry_after:.1f}s**.",
                color=discord.Color.orange(),
            )
        else:
            embed = discord.Embed(
                title="❌ Error",
                description=str(error),
                color=discord.Color.red(),
            )

        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
