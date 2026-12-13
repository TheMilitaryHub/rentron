"""Uptime Kuma push heartbeat.

When UPTIME_KUMA_PUSH_URL is set, the bot calls the monitor's push URL every
KUMA_PUSH_INTERVAL_SECONDS: status=up with the gateway latency while healthy,
status=down with the reason while not. If the process hangs or dies, pushes
stop and Kuma alerts after the monitor's heartbeat interval.

The push URL contains the monitor's secret token. It is read only from the
environment and never logged; logs name only the host.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Awaitable, Callable
from urllib.parse import urlencode, urlsplit, urlunsplit

import aiohttp

from utils.health import Health

logger = logging.getLogger("rentron.kuma")

DEFAULT_INTERVAL_SECONDS = 60
MIN_INTERVAL_SECONDS = 20


class PushConfigError(ValueError):
    """Invalid push URL; the message never contains the URL itself."""


def validate_push_url(url: str) -> str:
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        raise PushConfigError("UPTIME_KUMA_PUSH_URL is not a valid URL") from None
    segments = [s for s in parts.path.split("/") if s]
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username or parts.password or parts.fragment
            or len(segments) < 3 or segments[-3:-1] != ["api", "push"] or not segments[-1]):
        raise PushConfigError("UPTIME_KUMA_PUSH_URL must look like http(s)://host[:port]/api/push/<token>")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def push_target_host(url: str) -> str:
    return urlsplit(url).netloc


def build_push_url(base_url: str, health: Health, version: str = "") -> str:
    if health.healthy:
        msg = f"OK {version}".strip()
        params = {"status": "up", "msg": msg}
        if health.latency_ms is not None:
            params["ping"] = str(health.latency_ms)
    else:
        params = {"status": "down", "msg": health.reason[:200]}
    return f"{base_url}?{urlencode(params)}"


def interval_seconds() -> int:
    try:
        value = int(os.getenv("KUMA_PUSH_INTERVAL_SECONDS", DEFAULT_INTERVAL_SECONDS))
    except ValueError:
        return DEFAULT_INTERVAL_SECONDS
    return max(MIN_INTERVAL_SECONDS, value)


async def run(get_health: Callable[[], Health], *, url: str, version: str = "",
              interval: int | None = None,
              send: Callable[[str], Awaitable[None]] | None = None,
              iterations: int | None = None) -> None:
    """Push forever (or ``iterations`` times, for tests)."""
    base = validate_push_url(url)
    host = push_target_host(base)
    every = interval if interval is not None else interval_seconds()
    session: aiohttp.ClientSession | None = None

    async def default_send(target: str) -> None:
        nonlocal session
        if session is None or session.closed:
            session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        async with session.get(target) as resp:
            if resp.status != 200:
                raise RuntimeError(f"HTTP {resp.status}")
            body = await resp.json(content_type=None)
            if isinstance(body, dict) and body.get("ok") is False:
                raise RuntimeError(str(body.get("msg") or "push rejected")[:100])

    sender = send or default_send
    logger.info("Uptime Kuma heartbeat enabled: pushing to %s every %ss", host, every)
    last_problem: str | None = None
    last_state: bool | None = None
    count = 0
    try:
        while iterations is None or count < iterations:
            count += 1
            health = get_health()
            if health.healthy != last_state:
                logger.info("Uptime Kuma heartbeat: reporting %s (%s)",
                            "up" if health.healthy else "down", health.reason)
                last_state = health.healthy
            problem = None
            try:
                await sender(build_push_url(base, health, version))
            except Exception as exc:  # network errors must never stop the loop
                problem = f"{type(exc).__name__}: {exc}"[:200]
            if problem != last_problem:
                if problem:
                    logger.warning("Uptime Kuma push to %s failed: %s", host, problem)
                else:
                    logger.info("Uptime Kuma push to %s recovered", host)
                last_problem = problem
            if iterations is None or count < iterations:
                await asyncio.sleep(every)
    finally:
        if session is not None and not session.closed:
            await session.close()
