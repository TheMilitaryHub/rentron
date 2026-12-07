"""Format bot metrics without relying on host utilities."""

from datetime import timedelta


def format_bot_stats(
    *,
    uptime_seconds: float,
    latency_seconds: float,
    guild_count: int,
    member_count: int,
) -> str:
    uptime = timedelta(seconds=max(0, int(uptime_seconds)))
    latency_ms = max(0, round(latency_seconds * 1000))
    return (
        f"**Uptime:** {uptime}\n"
        f"**Gateway latency:** {latency_ms} ms\n"
        f"**Servers:** {guild_count}\n"
        f"**Members:** {member_count}"
    )
