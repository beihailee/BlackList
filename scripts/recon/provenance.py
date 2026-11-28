"""Provenance stamps shared by the offline analysis scripts.

Three fields, three different meanings:

- ``generated_at_utc``: when this analysis was first produced for the frozen
  snapshot; a refresh must keep it so the report stays reproducible.
- ``refreshed_at_utc``: when the same analysis was last recomputed.
- ``data_as_of_utc``: the newest input event the analysis actually covers.

Keeping them separate stops a re-run from making stale inputs look fresh.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

STAMP_FIELDS = ("generated_at_utc", "refreshed_at_utc", "data_as_of_utc")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_time(value) -> datetime | None:
    """Parse ISO-8601, epoch seconds or epoch milliseconds (TronGrid/TRON)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            number = int(text)
        except ValueError:
            return None
        parsed = datetime.fromtimestamp(number / 1000 if number > 10**11 else number, tz=timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def iso(value) -> str | None:
    parsed = parse_time(value)
    return parsed.isoformat(timespec="seconds") if parsed else None


def previous_generated_at(path: Path) -> str | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict):
        value = data.get("generated_at_utc")
        if value:
            return str(value)
    return None


def stamps(path: Path, data_as_of_utc: str | None, now: str | None = None,
           by_chain: dict[str, str] | None = None) -> dict:
    now = now or utc_now()
    result = {
        "generated_at_utc": previous_generated_at(path) or now,
        "refreshed_at_utc": now,
        "data_as_of_utc": data_as_of_utc,
    }
    if by_chain:
        result["data_as_of_by_chain"] = dict(sorted(by_chain.items()))
    return result


def max_time_in_csv(path: Path, columns: list[str]) -> str | None:
    best = None
    if not Path(path).is_file():
        return None
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            for column in columns:
                parsed = parse_time(row.get(column))
                if parsed and (best is None or parsed > best):
                    best = parsed
    return best.isoformat(timespec="seconds") if best else None


def min_time(*values: str | None) -> str | None:
    parsed = [item for item in (parse_time(value) for value in values) if item]
    return min(parsed).isoformat(timespec="seconds") if parsed else None
