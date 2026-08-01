"""
Announce cog — /announce <text>

Who can use it:
  Any member who has the role named by the ANNOUNCE_ROLE env var
  (default: "Comms Admin").

What it does:
  1. Posts a styled embed in the channel named by COMMS_CHANNEL (default: "comms").
  2. Queues the text in api_server.state so the SCP:RP addon can pick it up
     within its next poll cycle (default: every 10 s).
"""

import logging
import os
import time

import discord
from discord import app_commands
from discord.ext import commands

import api_server

log = logging.getLogger(__name__)


class Announce(commands.Cog, name="Announce"):
    """Broadcast messages to the SCP:RP in-game server."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.announce_role  = os.getenv("ANNOUNCE_ROLE",  "Comms Admin")
        self.comms_channel  = os.getenv("COMMS_CHANNEL",  "comms")

    # ── /announce ─────────────────────────────────────────────────────────────

    @app_commands.command(
        name="announce",
        description="Broadcast a message to the SCP:RP in-game server (Comms Admin only).",
    )
    @app_commands.describe(text="The message to announce in-game.")
    @app_commands.guild_only()
    async def announce(self, interaction: discord.Interaction, text: str) -> None:

        # ── Role guard ────────────────────────────────────────────────────────
        role = discord.utils.get(interaction.guild.roles, name=self.announce_role)
        if role is None or role not in interaction.user.roles:
            embed = discord.Embed(
                title="❌ Access Denied",
                description=(
                    f"You need the **{self.announce_role}** role to use this command.\n"
                    "Contact a server administrator if you believe this is an error."
                ),
                color=discord.Color.red(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        # ── Queue announcement for the SCP:RP addon ───────────────────────────
        async with api_server.lock:
            api_server.state["id"]        += 1
            api_server.state["text"]       = text
            api_server.state["author"]     = str(interaction.user)
            api_server.state["timestamp"]  = time.time()
            ann_id = api_server.state["id"]

        log.info("Announcement #%d queued by %s: %s", ann_id, interaction.user, text)

        # ── Post to comms channel ─────────────────────────────────────────────
        channel = discord.utils.get(
            interaction.guild.text_channels, name=self.comms_channel
        )
        comms_embed = discord.Embed(
            title="📢 In-Game Announcement",
            description=text,
            color=discord.Color.gold(),
        )
        comms_embed.set_author(
            name=str(interaction.user),
            icon_url=interaction.user.display_avatar.url,
        )
        comms_embed.set_footer(text=f"Announcement #{ann_id}  •  Will broadcast in-game shortly.")

        if channel:
            await channel.send(embed=comms_embed)

        # ── Confirm to the user ───────────────────────────────────────────────
        confirm_embed = discord.Embed(
            title="✅ Announcement Queued",
            description=(
                f"**Message:** {text}\n\n"
                f"Posted to {channel.mention if channel else f'`#{self.comms_channel}`'} "
                f"and queued for the in-game server (announcement #{ann_id})."
            ),
            color=discord.Color.green(),
        )
        await interaction.response.send_message(embed=confirm_embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Announce(bot))
