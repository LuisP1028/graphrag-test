"""Pure canonical formatting helpers tested against shared golden fixtures."""

from __future__ import annotations

import math
from datetime import datetime, timezone


def format_usd(value: float | None) -> str:
    """Format a USD dollar figure into canonical human-readable scale."""
    if value is None or not math.isfinite(value):
        return "—"
    if abs(value) < 0.5:
        return "$0"
    sign = "-" if value < 0 else ""
    mag = abs(value)
    if mag >= 1e12:
        return f"{sign}${mag / 1e12:.2f}T"
    if mag >= 1e9:
        return f"{sign}${mag / 1e9:.2f}B"
    if mag >= 1e6:
        return f"{sign}${mag / 1e6:.2f}M"
    if mag >= 1e3:
        return f"{sign}${mag / 1e3:.2f}K"
    return f"{sign}${mag:,.0f}"


def format_pct(ratio: float | None) -> str:
    """Format a decimal ratio (e.g., -0.0126) as percentage string (-1.26%)."""
    if ratio is None or not math.isfinite(ratio):
        return "—"
    pct = ratio * 100.0
    if abs(pct) < 0.005:
        return "0.00%"
    return f"{pct:.2f}%"


def format_utc(value: datetime | str | None) -> str:
    """Format a timestamp or ISO string into `YYYY-MM-DD HH:MM UTC`."""
    if value is None:
        return "—"
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return "—"
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    else:
        dt = value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M UTC")
