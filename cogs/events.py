"""
Event listeners — member join/leave, message logging, etc.
"""

import logging

import discord
from discord.ext import commands

log = logging.getLogger(__name__)


class Events(commands.Cog, name="Events"):
    """Guild event listeners."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ── Member join / leave ───────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        log.info("%s joined %s", member, member.guild.name)

        # Auto-assign Unverified role
        unverified_role = discord.utils.get(member.guild.roles, name="Unverified")
        if unverified_role:
            try:
                await member.add_roles(unverified_role, reason="Auto-assigned on join")
                log.info("Assigned Unverified role to %s in %s", member, member.guild.name)
            except discord.Forbidden:
                log.warning(
                    "Could not assign Unverified role to %s in %s — missing permissions.",
                    member, member.guild.name,
                )
        else:
            log.warning(
                "No 'Unverified' role found in %s — create a role named exactly 'Unverified'.",
                member.guild.name,
            )

        # Welcome DM
        try:
            embed = discord.Embed(
                title=f"👋 Welcome to {member.guild.name}!",
                description=(
                    f"Hey **{member.display_name}**, glad to have you here!\n"
                    "Use `/verify <roblox_username>` to verify your Roblox account and get full access."
                ),
                color=discord.Color.green(),
            )
            icon_url = member.guild.icon.url if member.guild.icon else None
            embed.set_thumbnail(url=icon_url)
            await member.send(embed=embed)
        except discord.Forbidden:
            pass  # member has DMs disabled

        # Post to #welcome channel if it exists
        welcome_channel = discord.utils.get(member.guild.text_channels, name="welcome")
        if welcome_channel:
            embed = discord.Embed(
                title="🎉 New Member!",
                description=f"Welcome {member.mention} to **{member.guild.name}**!",
                color=discord.Color.green(),
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.set_footer(text=f"Member #{member.guild.member_count}")
            await welcome_channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        log.info("%s left %s", member, member.guild.name)

        goodbye_channel = discord.utils.get(member.guild.text_channels, name="general")
        if goodbye_channel:
            embed = discord.Embed(
                description=f"**{member.display_name}** has left the server. 👋",
                color=discord.Color.light_grey(),
            )
            await goodbye_channel.send(embed=embed)

    # ── Message events ─────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return

        if "hello bot" in message.content.lower():
            embed = discord.Embed(
                description=f"Hello, {message.author.mention}! 👋",
                color=discord.Color.green(),
            )
            await message.reply(embed=embed)

    # ── Guild events ───────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        log.info("Joined guild: %s (ID: %s, members: %d)", guild.name, guild.id, guild.member_count)

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        log.info("Removed from guild: %s (ID: %s)", guild.name, guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Events(bot))
