#!/usr/bin/env python3
"""Compare our TronGrid event table with pinned public tracker snapshots.

C5 of the course feedback asks for a tracker reconciliation, and the remaining
caveat was that a tracker's numbers drift between snapshots. This script pins
the comparison to a **snapshot file** (raw payload + SHA-256 + retrieval time)
and reports both directions:

* how much of our event table the tracker covers (coverage);
* how many tracker rows inside the same window our table does not contain
  (residual), with a per-year breakdown so drift is visible instead of hidden
  in one number.

Inputs are local files only - no network here. Fetch the snapshot with
``scripts/collect_tracker_snapshots.py --source tronscan_blacklist`` first.

Usage::

    python3 scripts/compare_tracker_coverage.py \
        --tracker data/observations/trackers/tronscan_blacklist_20261127T123456Z.json \
        --events data/observations/tron-aligned/events.csv \
        --summary data/observations/tron-aligned/summary.json
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from recon.observation import ROOT, json_file, write_csv, write_json
from recon.provenance import stamps

SCHEMA_VERSION = "tracker_coverage.v1"
EVIDENCE_FIELDS = ("side transaction_hash time_utc address token amount_raw").split()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_tracker(path: Path) -> tuple[list[dict], dict]:
    body = json_file(path)
    if isinstance(body.get("rows"), list):
        rows = body["rows"]
    elif body.get("pages"):
        rows = [row for page in body["pages"] for row in page.get("data") or []]
    else:
        rows = body.get("data") or []
    if not rows:
        raise ValueError(f"{path}: no tracker rows")
    normalized = []
    for row in rows:
        stamp = row.get("time")
        tx = str(row.get("transHash") or row.get("transaction_hash") or "").lower()
        if stamp is None or not tx:
            continue
        normalized.append({
            "transaction_hash": tx,
            "time_utc": iso(int(stamp)),
            "timestamp": int(stamp),
            "address": str(row.get("blackAddress") or "").strip(),
            "token": str(row.get("tokenName") or "").strip(),
            "amount_raw": str(row.get("num") or ""),
        })
    meta = {"total_reported": body.get("total"), "rows": len(normalized),
            "page_size": body.get("page_size"), "retrieved_at_utc": body.get("retrieved_at_utc")}
    return normalized, meta


def load_events(path: Path, start_ms: int, end_ms: int) -> tuple[list[dict], dict]:
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for raw in csv.DictReader(stream):
            stamp = int(raw.get("timestamp_ms") or 0)
            if not start_ms <= stamp < end_ms:
                continue
            rows.append({
                "transaction_hash": (raw.get("transaction_hash") or "").lower(),
                "timestamp": stamp // 1000,
                "time_utc": iso(stamp / 1000),
                "address": (raw.get("address") or "").lower(),
                "event_type": (raw.get("event_type") or "").strip(),
            })
    return rows, {}


def year_of(row: dict) -> str:
    return row["time_utc"][:4]


def compare(ours: list[dict], tracker: list[dict], start_ms: int, end_ms: int) -> tuple[dict, list[dict]]:
    tracker_by_tx: dict[str, list[dict]] = defaultdict(list)
    for row in tracker:
        tracker_by_tx[row["transaction_hash"]].append(row)
    duplicates = {tx: len(rows) for tx, rows in tracker_by_tx.items() if len(rows) > 1}

    freezing = [row for row in ours if row["event_type"] == "freezing"]
    unfreezing = [row for row in ours if row["event_type"] == "unfreezing"]
    ours_by_tx = {row["transaction_hash"] for row in ours}

    matched = [row for row in freezing if row["transaction_hash"] in tracker_by_tx]
    missing = [row for row in freezing if row["transaction_hash"] not in tracker_by_tx]
    unfreezing_matched = [row for row in unfreezing if row["transaction_hash"] in tracker_by_tx]

    in_window = [row for row in tracker if start_ms // 1000 <= row["timestamp"] < end_ms // 1000]
    unmatched = [row for row in in_window if row["transaction_hash"] not in ours_by_tx]

    years: dict[str, dict] = {}
    for row in freezing:
        bucket = years.setdefault(year_of(row), {"ours": 0, "matched": 0})
        bucket["ours"] += 1
        if row["transaction_hash"] in tracker_by_tx:
            bucket["matched"] += 1
    for bucket in years.values():
        bucket["coverage_pct"] = round(100 * bucket["matched"] / bucket["ours"], 2) if bucket["ours"] else None

    coverage = {
        "ours_freezing": len(freezing),
        "ours_unfreezing": len(unfreezing),
        "freezing_matched_in_tracker": len(matched),
        "freezing_missing_in_tracker": len(missing),
        "freezing_coverage_pct": round(100 * len(matched) / len(freezing), 2) if freezing else None,
        "unfreezing_matched_in_tracker": len(unfreezing_matched),
        "tracker_rows_in_window": len(in_window),
        "tracker_rows_in_window_matched_ours": len(in_window) - len(unmatched),
        "tracker_rows_in_window_unmatched": len(unmatched),
        "tracker_unmatched_share_pct": round(100 * len(unmatched) / len(in_window), 2) if in_window else None,
        "duplicate_transaction_hashes": len(duplicates),
        "duplicate_extra_rows": sum(count - 1 for count in duplicates.values()),
        "by_year": dict(sorted(years.items())),
    }
    evidence = [
        {"side": "ours_missing", "transaction_hash": row["transaction_hash"], "time_utc": row["time_utc"],
         "address": row["address"], "token": "USDT", "amount_raw": ""} for row in missing
    ] + [
        {"side": "tracker_unmatched", "transaction_hash": row["transaction_hash"], "time_utc": row["time_utc"],
         "address": row["address"], "token": row["token"], "amount_raw": row["amount_raw"]} for row in unmatched
    ]
    return coverage, evidence


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracker", type=Path, default=None)
    parser.add_argument("--events", type=Path, default=ROOT / "data/observations/tron-aligned/events.csv")
    parser.add_argument("--summary", type=Path, default=ROOT / "data/observations/tron-aligned/summary.json")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "data/observations/expansion/tracker_coverage.json")
    args = parser.parse_args()
    tracker_path = args.tracker
    if tracker_path is None:
        candidates = sorted((ROOT / "data/observations/trackers").glob("tronscan_blacklist_*.json"))
        if not candidates:
            raise SystemExit("no tronscan snapshot; run collect_tracker_snapshots.py --source tronscan_blacklist")
        tracker_path = candidates[-1]
    summary = json_file(args.summary)
    start_ms = int(summary["start_ms"])
    end_ms = int(summary["requested_end_exclusive_ms"])
    tracker, tracker_meta = load_tracker(tracker_path)
    ours, _ = load_events(args.events, start_ms, end_ms)
    coverage, evidence = compare(ours, tracker, start_ms, end_ms)
    report = {
        "schema_version": SCHEMA_VERSION,
        **stamps(args.output, iso((end_ms - 1) / 1000)),
        "window": {"start_utc": iso(start_ms / 1000), "end_exclusive_utc": iso(end_ms / 1000)},
        "tracker": {"source": "tronscan_blacklist", "path": str(tracker_path.relative_to(ROOT)),
                    "sha256": sha256(tracker_path), **tracker_meta,
                    "by_token": dict(Counter(row["token"] for row in tracker))},
        "ours": {"path": str(args.events.relative_to(ROOT)), "sha256": sha256(args.events),
                 "freezing": coverage["ours_freezing"], "unfreezing": coverage["ours_unfreezing"]},
        "coverage": coverage,
        "evidence": {"rows": len(evidence), "csv": str(args.output.with_name("tracker_coverage_evidence.csv").relative_to(ROOT))},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    write_csv(args.output.with_name("tracker_coverage_evidence.csv"), EVIDENCE_FIELDS, evidence)
    print(json.dumps({k: coverage[k] for k in ("freezing_coverage_pct", "freezing_missing_in_tracker",
                                              "tracker_rows_in_window", "tracker_rows_in_window_unmatched",
                                              "duplicate_transaction_hashes")}, ensure_ascii=False))
    print(f"wrote {args.output} (+ {len(evidence)} evidence rows)")


if __name__ == "__main__":
    main()
