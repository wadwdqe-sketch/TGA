"""
Discord Bot — entry point.
Run: python app.py
"""

import os
import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("bot")

# ── Intents ───────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

# ── Bot ───────────────────────────────────────────────────────────────────────
bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None,  # We use a custom /help slash command
)

COGS = ["cogs.general", "cogs.moderation", "cogs.events", "cogs.verification"]


# ── Prefix command error handler ──────────────────────────────────────────────
@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
    """
    Suppress CommandNotFound so the console stays clean.
    Users who type 'help' or '/verify' as plain text get a helpful nudge
    instead of a silent error log.
    """
    if isinstance(error, commands.CommandNotFound):
        # Only reply in guild channels, not DMs (DMs are used by the verify flow)
        if ctx.guild:
            embed = discord.Embed(
                description=(
                    "Use **slash commands** (type `/` to see the full list).\n"
                    "Try `/help` for an overview of all commands."
                ),
                color=discord.Color.blurple(),
            )
            try:
                await ctx.reply(embed=embed, delete_after=10)
            except discord.HTTPException:
                pass
        return
    # Re-raise all other errors so they surface normally
    raise error


# ── Global slash-command error handler ────────────────────────────────────────
@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
) -> None:
    if isinstance(error, app_commands.MissingPermissions):
        perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
        desc = f"You need the {perms} permission(s) to use this command."
    elif isinstance(error, app_commands.BotMissingPermissions):
        perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
        desc = f"I need the {perms} permission(s) to do that."
    elif isinstance(error, app_commands.CommandOnCooldown):
        desc = f"Slow down! Try again in **{error.retry_after:.1f}s**."
    elif isinstance(error, app_commands.NoPrivateMessage):
        desc = "This command can only be used in a server."
    else:
        desc = str(error)
        log.error("Unhandled slash error: %s", error)

    embed = discord.Embed(title="❌ Error", description=desc, color=discord.Color.red())

    try:
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)
    except discord.HTTPException:
        pass


# ── Sync helper ───────────────────────────────────────────────────────────────
async def sync_commands() -> None:
    """
    Sync slash commands globally.
    We only do a single global sync — doing both a per-guild copy AND a global
    sync with the same command names causes them to appear twice in the / menu.
    Global commands can take up to an hour to propagate to new servers, but
    they won't duplicate.
    """
    try:
        cmds = await bot.tree.sync()
        log.info("Global sync OK: %d cmd(s)", len(cmds))
    except discord.HTTPException as e:
        log.warning("Global sync failed: %s", e)


# ── Events ────────────────────────────────────────────────────────────────────
@bot.event
async def on_ready() -> None:
    log.info("Logged in as %s (ID: %s)", bot.user, bot.user.id)
    log.info("Connected to %d guild(s)", len(bot.guilds))
    await sync_commands()
    log.info("Synced %d slash command(s)", len(bot.tree.get_commands()))
    await bot.change_presence(
        activity=discord.Activity(type=discord.ActivityType.listening, name="/help")
    )


@bot.event
async def on_guild_join(guild: discord.Guild) -> None:
    """Log when the bot joins a new guild. Commands are already global."""
    log.info("Joined guild: %s (%s)", guild.name, guild.id)


# ── Main ──────────────────────────────────────────────────────────────────────
async def main() -> None:
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "DISCORD_TOKEN is not set. "
            "Add it as a secret named DISCORD_TOKEN in your environment."
        )

    async with bot:
        for cog in COGS:
            try:
                await bot.load_extension(cog)
                log.info("Loaded cog: %s", cog)
            except Exception as exc:
                log.error("Failed to load %s: %s", cog, exc, exc_info=True)
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
