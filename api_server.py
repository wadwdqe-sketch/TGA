"""
Lightweight aiohttp API server — runs alongside the Discord bot.

Endpoints:
  GET  /api/announcement          — latest queued /announce message
  GET  /api/checkmod?username=X   — returns all mod roles for a verified Roblox user
  POST /api/log                   — receive cuff / arrest logs from the game and post to #arrests
  GET  /health                    — uptime check
"""

import asyncio
import logging
import os
import time

from aiohttp import web
import discord

log = logging.getLogger(__name__)

# ── Shared state ──────────────────────────────────────────────────────────────

state: dict = {
    "id":        0,
    "text":      None,
    "author":    None,
    "timestamp": 0.0,
}

mod_cache: dict[str, list[str]] = {}

lock = asyncio.Lock()

# Will be set by app.py after the bot is created
bot: discord.Client | None = None


# ── Auth ──────────────────────────────────────────────────────────────────────

def _auth_check(request: web.Request) -> bool:
    api_key = os.getenv("ANNOUNCE_API_KEY", "")
    if not api_key:
        return True
    return request.headers.get("Authorization", "") == f"Bearer {api_key}"


# ── Route handlers ────────────────────────────────────────────────────────────

async def handle_announcement(request: web.Request) -> web.Response:
    """GET /api/announcement — latest queued announcement."""
    if not _auth_check(request):
        return web.json_response({"error": "Unauthorized"}, status=401)
    async with lock:
        payload = dict(state)
    return web.json_response(payload)


async def handle_checkmod(request: web.Request) -> web.Response:
    """
    GET /api/checkmod?username=<RobloxUsername>

    Returns:
      { "found": true,  "mods": ["Officer", "Agent"] }  — verified, has mod roles
      { "found": true,  "mods": [] }                     — verified, no mod roles
      { "found": false, "mods": [] }                     — not verified in Discord
    """
    if not _auth_check(request):
        return web.json_response({"error": "Unauthorized"}, status=401)

    username = request.rel_url.query.get("username", "").strip().lower()
    if not username:
        return web.json_response({"error": "Missing username parameter"}, status=400)

    if username not in mod_cache:
        return web.json_response({"found": False, "mods": []})

    return web.json_response({"found": True, "mods": mod_cache[username]})


async def handle_log(request: web.Request) -> web.Response:
    """POST /api/log — receives cuff/arrest events from the game and posts to #arrests."""
    if not _auth_check(request):
        return web.json_response({"error": "Unauthorized"}, status=401)

    if bot is None:
        return web.json_response({"error": "Bot not ready"}, status=503)

    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    log_type = data.get("type", "unknown")
    title = data.get("title", "Log")

    # Build embed
    embed = discord.Embed(title=title, color=discord.Color.red())

    if log_type == "cuffed":
        embed.add_field(
            name="Cuffed User",
            value=f"{data.get('cuffedUser', '?')} [{data.get('cuffedTeam', '?')}]",
            inline=False
        )
        embed.add_field(
            name="Officer",
            value=f"{data.get('officer', '?')} [{data.get('officerTeam', '?')}]",
            inline=False
        )
        embed.add_field(name="Time", value=data.get("time", "Unknown"), inline=False)

    elif log_type == "arrest":
        embed.add_field(name="Arrested User", value=data.get("arrestedUser", "?"), inline=False)
        embed.add_field(
            name="Officer",
            value=f"{data.get('officer', '?')} [{data.get('officerTeam', '?')}]",
            inline=False
        )
        embed.add_field(name="Reason", value=data.get("reason", "No reason"), inline=False)
        embed.add_field(name="Duration", value=f"{data.get('duration', '?')} seconds", inline=False)
        embed.add_field(name="Time", value=data.get("time", "Unknown"), inline=False)

    else:
        # generic fallback
        for k, v in data.items():
            if k not in ("type", "title"):
                embed.add_field(name=str(k), value=str(v), inline=False)

    # Find #arrests channel
    channel = None
    for guild in bot.guilds:
        channel = discord.utils.get(guild.text_channels, name="arrests")
        if channel:
            break

    if channel is None:
        log.warning("No #arrests channel found in any guild")
        return web.json_response({"error": "Channel #arrests not found"}, status=404)

    try:
        await channel.send(embed=embed)
        log.info("Posted %s log to #arrests", log_type)
        return web.json_response({"ok": True})
    except Exception as e:
        log.error("Failed to send to #arrests: %s", e)
        return web.json_response({"error": str(e)}, status=500)


async def handle_health(request: web.Request) -> web.Response:
    """GET /health — uptime check."""
    return web.json_response({"status": "ok", "uptime": time.time()})


# ── App factory ───────────────────────────────────────────────────────────────

def create_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/api/announcement", handle_announcement)
    app.router.add_get("/api/checkmod", handle_checkmod)
    app.router.add_post("/api/log", handle_log)
    app.router.add_get("/health", handle_health)
    return app


async def start_server() -> None:
    port = int(os.getenv("PORT", "8080"))
    app = create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("API server listening on port %d", port)
