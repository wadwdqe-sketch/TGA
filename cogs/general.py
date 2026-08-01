"""
General slash commands — ping, help, info, avatar, say, hello.
"""

import platform
import time

import discord
from discord import app_commands
from discord.ext import commands


class General(commands.Cog, name="General"):
    """Everyday utility commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._start_time = time.monotonic()

    # ── /ping ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="ping", description="Check the bot's latency.")
    async def ping(self, interaction: discord.Interaction) -> None:
        latency_ms = round(self.bot.latency * 1000)
        embed = discord.Embed(
            title="🏓 Pong!",
            description=f"Gateway latency: **{latency_ms} ms**",
            color=discord.Color.green(),
        )
        await interaction.response.send_message(embed=embed)

    # ── /help ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="help", description="Show all available commands.")
    async def help(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="📖 Command List",
            description="All commands use Discord's slash command system. Type `/` to browse them.",
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="🔧 General",
            value=(
                "`/ping` — Check bot latency\n"
                "`/help` — Show this message\n"
                "`/info` — Bot information\n"
                "`/avatar [member]` — Show a member's avatar\n"
                "`/say <message>` — Make the bot say something\n"
                "`/hello` — Say hello"
            ),
            inline=False,
        )
        embed.add_field(
            name="🔨 Moderation",
            value=(
                "`/kick <member> [reason]` — Kick a member\n"
                "`/ban <member> [reason]` — Ban a member\n"
                "`/unban <user_id>` — Unban a user by ID\n"
                "`/mute <member> [minutes] [reason]` — Timeout a member\n"
                "`/unmute <member>` — Remove a timeout\n"
                "`/clear [amount]` — Delete messages"
            ),
            inline=False,
        )
        embed.add_field(
            name="🎮 Verification",
            value=(
                "`/verify <roblox_username>` — Link your Roblox account\n"
                "`/unverify` — Remove your Roblox verification"
            ),
            inline=False,
        )
        embed.add_field(
            name="📢 SCP:RP Comms (Comms Admin only)",
            value=(
                "`/announce <text>` — Broadcast a message to the in-game server\n"
                "Requires the **Comms Admin** role (configurable via `ANNOUNCE_ROLE`)."
            ),
            inline=False,
        )
        embed.set_footer(
            text=f"Bot: {self.bot.user}  •  All commands are slash commands.",
            icon_url=self.bot.user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /info ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="info", description="Show bot information.")
    async def info(self, interaction: discord.Interaction) -> None:
        uptime_s = int(time.monotonic() - self._start_time)
        hours, remainder = divmod(uptime_s, 3600)
        minutes, seconds = divmod(remainder, 60)

        embed = discord.Embed(title="🤖 Bot Info", color=discord.Color.blurple())
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.add_field(name="Discord.py", value=discord.__version__, inline=True)
        embed.add_field(name="Python", value=platform.python_version(), inline=True)
        embed.add_field(name="Uptime", value=f"{hours}h {minutes}m {seconds}s", inline=True)
        embed.add_field(name="Guilds", value=str(len(self.bot.guilds)), inline=True)
        embed.add_field(
            name="Users",
            value=str(sum(g.member_count or 0 for g in self.bot.guilds)),
            inline=True,
        )
        embed.add_field(
            name="Commands",
            value=str(len(self.bot.tree.get_commands())),
            inline=True,
        )
        await interaction.response.send_message(embed=embed)

    # ── /avatar ───────────────────────────────────────────────────────────────

    @app_commands.command(name="avatar", description="Show a member's avatar.")
    @app_commands.describe(member="The member whose avatar to show (defaults to you).")
    async def avatar(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ) -> None:
        target = member or interaction.user
        embed = discord.Embed(
            title=f"🖼️ {target.display_name}'s Avatar",
            color=target.color if isinstance(target, discord.Member) else discord.Color.blurple(),
        )
        embed.set_image(url=target.display_avatar.url)
        embed.set_footer(
            text=f"Requested by {interaction.user}",
            icon_url=interaction.user.display_avatar.url,
        )
        await interaction.response.send_message(embed=embed)

    # ── /say ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="say", description="Make the bot say something.")
    @app_commands.describe(message="The message for the bot to send.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def say(self, interaction: discord.Interaction, message: str) -> None:
        embed = discord.Embed(description=message, color=discord.Color.blurple())
        embed.set_footer(
            text=f"Sent by {interaction.user}",
            icon_url=interaction.user.display_avatar.url,
        )
        await interaction.response.send_message("✅ Message sent!", ephemeral=True)
        await interaction.channel.send(embed=embed)

    # ── /hello ────────────────────────────────────────────────────────────────

    @app_commands.command(name="hello", description="Say hello to the bot!")
    async def hello(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="👋 Hello!",
            description=f"Hey there, {interaction.user.mention}! How's it going?",
            color=discord.Color.green(),
        )
        await interaction.response.send_message(embed=embed)

    # ── Error handling ────────────────────────────────────────────────────────

    @say.error
    async def say_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            embed = discord.Embed(
                title="❌ Missing Permissions",
                description="You need the **Manage Messages** permission to use this command.",
                color=discord.Color.red(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(General(bot))
