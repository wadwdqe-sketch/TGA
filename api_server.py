"""
Lightweight aiohttp API server — runs alongside the Discord bot.
The SCP:RP server addon polls GET /api/announcement to pick up
messages queued by the /announce slash command.

Environment variables used:
  PORT              — port to listen on (Railway sets this automatically)
  ANNOUNCE_API_KEY  — secret the addon must send as  Authorization: Bearer <key>
"""

import asyncio
import logging
import os
import time

from aiohttp import web

log = logging.getLogger(__name__)

# ── Shared state (written by the announce cog, read by this server) ───────────
state: dict = {
    "id":        0,
    "text":      None,
    "author":    None,
    "timestamp": 0.0,
}
lock = asyncio.Lock()


# ── Route handlers ────────────────────────────────────────────────────────────

async def handle_announcement(request: web.Request) -> web.Response:
    """
    GET /api/announcement
    Returns the latest queued announcement as JSON.
    Requires  Authorization: Bearer <ANNOUNCE_API_KEY>  header.
    """
    api_key = os.getenv("ANNOUNCE_API_KEY", "")
    if api_key:
        auth = request.headers.get("Authorization", "")
        if auth != f"Bearer {api_key}":
            return web.json_response({"error": "Unauthorized"}, status=401)

    async with lock:
        payload = dict(state)

    return web.json_response(payload)


async def handle_health(request: web.Request) -> web.Response:
    """GET /health — simple uptime check (no auth required)."""
    return web.json_response({"status": "ok", "uptime": time.time()})


# ── App factory ───────────────────────────────────────────────────────────────

def create_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/api/announcement", handle_announcement)
    app.router.add_get("/health",           handle_health)
    return app


async def start_server() -> None:
    """Start the aiohttp server as a background asyncio task."""
    port = int(os.getenv("PORT", "8080"))
    app  = create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("API server listening on port %d", port)
