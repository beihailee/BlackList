#!/usr/bin/env python3
"""Aggregate the multi-window outflow query into a sensitivity table.

A11 of the course feedback asks how sensitive the pre-freeze outflow share is to
the chosen window. The Dune query ``docs/dune-sql/outflow_window_sensitivity.sql``
returns one row per (cohort, address, token, freeze_time) with gross/labeled
totals for 6h / 12h / 1d / 3d / 7d / 30d. This script folds those rows into
per-cohort, per-window aggregates, including the "cluster minus the exchange hot
wallet" variant, and writes a compact JSON for the dashboard.

Usage::

    python3 scripts/analyze_outflow_window_sensitivity.py \
        --csv data/observations/expansion/outflow_window_sensitivity.csv
"""
from __future__ import annotations

import argparse
import csv
from decimal import Decimal
from pathlib import Path

from recon.observation import ROOT, write_json
from recon.provenance import max_time_in_csv, stamps

SCHEMA_VERSION = "outflow_window_sensitivity.v1"
WINDOWS = ("6h", "12h", "1d", "3d", "7d", "30d")
DECIMALS = 6
HOT_WALLET = "0x28c6c06298d514db089934071355e5743bf21d60"


def sha256_file(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def token(raw: int) -> str:
    return str(Decimal(raw) / (Decimal(10) ** DECIMALS))


def share(labeled: int, gross: int) -> str | None:
    return None if gross <= 0 else str(Decimal(labeled) / Decimal(gross))


def load_rows(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for raw in csv.DictReader(stream):
            rows.append({
                "cohort": (raw.get("cohort") or "").strip(),
                "address": (raw.get("address") or "").strip().lower(),
                "token": (raw.get("token") or "").strip(),
                "freeze_time": (raw.get("freeze_time") or "").strip(),
                "transfer_count": int(raw.get("transfer_count") or 0),
                **{f"gross_{window}_raw": int(raw.get(f"gross_{window}_raw") or 0) for window in WINDOWS},
                **{f"labeled_{window}_raw": int(raw.get(f"labeled_{window}_raw") or 0) for window in WINDOWS},
            })
    if not rows:
        raise ValueError(f"{path}: no rows")
    return rows


def aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {"events": 0, "by_window": {}}
    by_window = {}
    for window in WINDOWS:
        gross = sum(row[f"gross_{window}_raw"] for row in rows)
        labeled = sum(row[f"labeled_{window}_raw"] for row in rows)
        by_window[window] = {
            "events": len(rows),
            "events_with_outflow": sum(1 for row in rows if row[f"gross_{window}_raw"] > 0),
            "gross_raw": str(gross),
            "gross_token": token(gross),
            "labeled_raw": str(labeled),
            "labeled_token": token(labeled),
            "labeled_share": share(labeled, gross),
        }
    return {"events": len(rows), "by_window": by_window}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path,
                        default=ROOT / "data/observations/expansion/outflow_window_sensitivity.csv")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "data/observations/expansion/outflow_window_sensitivity.json")
    parser.add_argument("--execution-id", default="")
    parser.add_argument("--sql-file", type=Path,
                        default=ROOT / "docs/dune-sql/outflow_window_sensitivity.sql")
    args = parser.parse_args()
    rows = load_rows(args.csv)
    cohorts = {}
    for cohort in sorted({row["cohort"] for row in rows}):
        subset = [row for row in rows if row["cohort"] == cohort]
        block = aggregate(subset)
        block["tokens"] = sorted({row["token"] for row in subset})
        if cohort == "oct29_2026_cluster":
            rest = [row for row in subset if row["address"] != HOT_WALLET]
            block["excluding_hot_wallet"] = {"address": HOT_WALLET, **aggregate(rest)}
        cohorts[cohort] = block
    report = {
        "schema_version": SCHEMA_VERSION,
        **stamps(args.output, max_time_in_csv(args.csv, ["freeze_time"])),
        "decimals": DECIMALS,
        "windows": list(WINDOWS),
        "cohorts": cohorts,
        "source": {"path": str(args.csv), "sha256": sha256_file(args.csv),
                   "query": "docs/dune-sql/outflow_window_sensitivity.sql",
                   "sql_sha256": sha256_file(args.sql_file) if args.sql_file.is_file() else None,
                   "execution_id": args.execution_id},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    for cohort, block in cohorts.items():
        line = " ".join(f"{w}={block['by_window'][w]['labeled_share']}" for w in WINDOWS)
        print(f"{cohort}: {line}")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
