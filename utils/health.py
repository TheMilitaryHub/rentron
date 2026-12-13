"""Bot health evaluation shared by /healthz and the Uptime Kuma heartbeat.

"Healthy" means startup finished, the Discord gateway session is open and
ready, and gateway latency is a finite number below the configured limit.
A container whose port is open but whose bot lost Discord is not healthy.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

DEFAULT_MAX_LATENCY_SECONDS = 10.0


def max_latency_seconds() -> float:
    try:
        value = float(os.getenv("HEALTH_MAX_LATENCY_SECONDS", DEFAULT_MAX_LATENCY_SECONDS))
    except ValueError:
        return DEFAULT_MAX_LATENCY_SECONDS
    return value if value > 0 and math.isfinite(value) else DEFAULT_MAX_LATENCY_SECONDS


@dataclass(frozen=True)
class Health:
    healthy: bool
    reason: str
    latency_ms: int | None
    details: dict = field(default_factory=dict)

    def as_json(self) -> dict:
        return {"healthy": self.healthy, "reason": self.reason,
                "latency_ms": self.latency_ms, **self.details}


def evaluate(*, startup_done: bool, ready: bool, closed: bool, latency: float | None,
             max_latency: float | None = None, details: dict | None = None) -> Health:
    limit = max_latency if max_latency is not None else max_latency_seconds()
    finite = latency is not None and math.isfinite(latency) and latency >= 0
    latency_ms = round(latency * 1000) if finite else None
    extra = dict(details or {})
    if not startup_done:
        return Health(False, "startup not finished", latency_ms, extra)
    if closed:
        return Health(False, "Discord client closed", latency_ms, extra)
    if not ready:
        return Health(False, "Discord gateway not ready", latency_ms, extra)
    if not finite:
        return Health(False, "no gateway heartbeat yet", None, extra)
    if latency > limit:
        return Health(False, f"gateway latency {latency_ms} ms over {round(limit * 1000)} ms", latency_ms, extra)
    return Health(True, "OK", latency_ms, extra)


def evaluate_bot(bot, *, startup_done: bool, details: dict | None = None) -> Health:
    return evaluate(
        startup_done=startup_done,
        ready=bot.is_ready(),
        closed=bot.is_closed(),
        latency=bot.latency,
        details=details,
    )
