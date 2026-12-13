"""Reading the Minecraft top-money list for the MC money role sync."""

from __future__ import annotations

from pathlib import Path


def read_top_money_uuids(path: Path | None) -> tuple[list[str] | None, str | None]:
    """Return (uuids, problem). uuids is None when the data is unusable.

    Missing, unreadable or empty data is never treated as "nobody is in the
    top 10": acting on it would strip the role from every holder.
    """
    if path is None:
        return None, "MC_TOP_MONEY_FILE is not set"
    if not path.is_file():
        return None, f"top money file {path} does not exist or is not a file"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"could not read top money file {path}: {exc.__class__.__name__}"
    uuids = [line.strip() for line in lines if line.strip()][:10]
    if not uuids:
        return None, f"top money file {path} is empty"
    return uuids, None
