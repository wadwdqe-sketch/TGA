"""
Mod Sync cog — syncs Discord roles → in-game :mod permissions automatically.

How it works:
  - Reads MOD_ROLES env var to get CustomMod → RoleId mappings.
  - Keeps a cache of verified Roblox usernames (Discord nicknames) and which
    custom mods they qualify for based on their Discord roles.
  - Rebuilds every 60 seconds and updates instantly on any role change.
  - The SCP:RP Lua addon polls GET /api/checkmod?username=X to get the list.

Env vars:
  GUILD_ID   — Your Discord server ID (required)
  MOD_ROLES  — Comma-separated CustomMod:RoleId pairs
               Example: Officer:1489004541755134073,Agent:111222333,Director:444555666
"""

import logging
import os

import discord
from discord.ext import commands, tasks

import api_server

log = logging.getLogger(__name__)

GUILD_ID = int(os.getenv("GUILD_ID", "0"))


def _parse_mod_roles() -> dict[str, int]:
    """
    Parses MOD_ROLES env var into { "CustomModName": role_id } dict.
    Format: Officer:1489004541755134073,Agent:111222333
    """
    raw = os.getenv("MOD_ROLES", "").strip()
    if not raw:
        log.warning("[ModSync] MOD_ROLES is not set — no mods will be synced.")
        return {}

    result = {}
    for entry in raw.split(","):
        entry = entry.strip()
        if ":" not in entry:
            log.warning("[ModSync] Skipping invalid MOD_ROLES entry (no colon): %r", entry)
            continue
        mod_name, role_id_str = entry.split(":", 1)
        mod_name = mod_name.strip()
        role_id_str = role_id_str.strip()
        try:
            result[mod_name] = int(role_id_str)
        except ValueError:
            log.warning("[ModSync] Skipping invalid role ID for %r: %r", mod_name, role_id_str)

    log.info("[ModSync] Loaded %d mod mapping(s): %s",
             len(result), ", ".join(f"{k}→{v}" for k, v in result.items()))
    return result


class ModSync(commands.Cog, name="ModSync"):
    """Keeps the mod role cache in sync with the Discord guild."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.mod_roles = _parse_mod_roles()   # { "Officer": 1234, "Agent": 5678 }
        self.sync_loop.start()

    def cog_unload(self) -> None:
        self.sync_loop.cancel()

    # ── Cache builder ─────────────────────────────────────────────────────────

    def _rebuild_cache(self) -> None:
        if not GUILD_ID:
            log.error("[ModSync] GUILD_ID is not set — cannot sync.")
            return
        if not self.mod_roles:
            return

        guild = self.bot.get_guild(GUILD_ID)
        if not guild:
            log.warning("[ModSync] Guild %d not found.", GUILD_ID)
            return

        # Pre-fetch role objects once
        role_objects: dict[str, discord.Role | None] = {}
        for mod_name, role_id in self.mod_roles.items():
            role_objects[mod_name] = guild.get_role(role_id)
            if not role_objects[mod_name]:
                log.warning("[ModSync] Role ID %d for %r not found in guild.", role_id, mod_name)

        new_cache: dict[str, list[str]] = {}

        for member in guild.members:
            nick = member.nick
            if not nick:
                continue  # not verified — no Roblox username linked

            mods = [
                mod_name
                for mod_name, role in role_objects.items()
                if role and role in member.roles
            ]
            new_cache[nick.lower()] = mods

        api_server.mod_cache = new_cache

        # Log summary
        total_verified = len(new_cache)
        total_modded   = sum(1 for mods in new_cache.values() if mods)
        log.info("[ModSync] Cache rebuilt — %d verified, %d with at least one mod role.",
                 total_verified, total_modded)

    # ── Periodic sync ─────────────────────────────────────────────────────────

    @tasks.loop(minutes=1)
    async def sync_loop(self) -> None:
        self._rebuild_cache()

    @sync_loop.before_loop
    async def before_sync(self) -> None:
        await self.bot.wait_until_ready()
        self._rebuild_cache()

    # ── Real-time listener ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        """Instantly update cache when someone's roles or nickname change."""
        if after.guild.id != GUILD_ID:
            return

        # Get current role objects
        relevant_role_ids = set(self.mod_roles.values())
        before_role_ids   = {r.id for r in before.roles}
        after_role_ids    = {r.id for r in after.roles}

        roles_changed = before_role_ids != after_role_ids
        nick_changed  = before.nick != after.nick

        if not roles_changed and not nick_changed:
            return

        # Remove old nickname entry if nickname changed
        if nick_changed and before.nick:
            api_server.mod_cache.pop(before.nick.lower(), None)

        # Add/update new entry
        new_nick = after.nick
        if not new_nick:
            return

        mods = []
        for mod_name, role_id in self.mod_roles.items():
            role = after.guild.get_role(role_id)
            if role and role in after.roles:
                mods.append(mod_name)

        api_server.mod_cache[new_nick.lower()] = mods
        log.info("[ModSync] Updated %s → mods: %s", new_nick, mods or "none")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModSync(bot))
