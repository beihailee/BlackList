"""Poll confirmed TRON USDT events after the fixed research cutoff."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from statistics import median
import sys
from time import sleep

from backfill_tron_usdt import ALPHABET, events_for_window, millis, receipt_status
from recon.observation import Http, ROOT, json_file, number, utc_now, write_csv, write_json

STUDY_END = "2026-11-13T07:44:48Z"
ROLLING_CHECKPOINT = ROOT / "data/observations/archive/rolling_checkpoint.json"
TRON_USDT_EVM = "0xa614f803b6fd780986a42c78ec9c7f77e6ded13c"
BALANCE_OF_SELECTOR = "0x70a08231"


def default_start_utc():
    if ROLLING_CHECKPOINT.is_file():
        try:
            cp = json_file(ROLLING_CHECKPOINT)
            if cp.get("tron_next_start_utc") and millis(cp["tron_next_start_utc"]) >= millis(STUDY_END):
                return cp["tron_next_start_utc"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return STUDY_END


def tron_to_evm_hex(base58_addr: str) -> str:
    value = 0
    for ch in base58_addr:
        value = value * 58 + ALPHABET.index(ch)
    raw = value.to_bytes(25, "big")
    return raw[1:21].hex()


def fetch_tron_observed_balance(api, base58_addr: str) -> str:
    try:
        rpc_url = getattr(api, "base", "").rstrip("/")
        if not rpc_url.startswith("http"):
            return ""
        rpc = Http(rpc_url + "/jsonrpc", getattr(api, "headers", None))
        data = BALANCE_OF_SELECTOR + "0" * 24 + tron_to_evm_hex(base58_addr)
        res = rpc.rpc("eth_call", [{"to": TRON_USDT_EVM, "data": data}, "latest"])
        clean = (res or "").removeprefix("0x")
        return str(int(clean, 16)) if clean else ""
    except Exception:
        return ""
SCHEMA = """
CREATE TABLE IF NOT EXISTS cursor (
    id INTEGER PRIMARY KEY CHECK (id=1), start_ms INTEGER NOT NULL, next_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS observed (
    tx TEXT, log INTEGER, ts INTEGER, row TEXT, PRIMARY KEY (tx, log)
);
CREATE INDEX IF NOT EXISTS observed_time ON observed(ts);
CREATE TABLE IF NOT EXISTS windows (
    start_ms INTEGER, end_ms INTEGER, inserted INTEGER, checked_at TEXT
);
"""
FIELDS = ("chain token event_type transaction_hash log_index block_number timestamp_ms "
          "address contract first_observed_at observation_mode observed_balance_raw").split()


def initialize(db, start, strict=True):
    """Prepare the checkpoint table and return the stored start.

    ``strict`` is used when the caller passed an explicit start: a mismatch then
    means the directory was created for another observation window and must be
    rejected. When the start comes from the default (``strict=False``), an
    existing checkpoint is resumed instead of failing - the rolling archive may
    have advanced past the original start, which used to make ``--live`` crash.
    """
    db.executescript(SCHEMA)
    with db:
        db.execute("INSERT OR IGNORE INTO cursor VALUES (1,?,?)", (start, start))
        stored = db.execute("SELECT start_ms FROM cursor").fetchone()[0]
        if stored != start:
            if strict:
                raise ValueError("Use another output directory for a different initial timestamp")
            print(f"TRON: resume existing checkpoint (stored start_ms={stored}, default={start})",
                  file=sys.stderr, flush=True)
        return stored


def with_rate_limit_retry(call, attempts=4, delay=20):
    """TronGrid's events endpoint keeps returning 429 for tens of seconds after a burst."""
    for attempt in range(attempts):
        try:
            return call()
        except RuntimeError as exc:
            if "HTTP 429" not in str(exc) or attempt == attempts - 1:
                raise
            print(f"TRON: rate limited, retrying in {delay}s", file=sys.stderr, flush=True)
            sleep(delay)


def scan(db, api, *, lag_ms, overlap_ms, window_ms, incremental):
    head = api.request("/walletsolidity/getnowblock")
    raw = head["block_header"]["raw_data"]
    height = number(raw["number"])
    timestamp = number(raw["timestamp"])
    block_hash = head["blockID"]
    if height <= 0 or len(block_hash) != 64 or int(block_hash, 16) >> 192 != height:
        raise ValueError("Invalid TRON solidified block identifier")
    settled_end = timestamp - lag_ms + 1
    start, cursor = db.execute("SELECT start_ms,next_ms FROM cursor").fetchone()
    if settled_end < cursor and cursor != start:
        raise ValueError("TRON source is behind the saved checkpoint")
    first = max(start, cursor - overlap_ms)
    while first < settled_end:
        end = min(first + window_ms, settled_end)
        rows = with_rate_limit_retry(lambda: events_for_window(api, first, end, height, pace=2.5))
        saved = {
            (tx, log): json.loads(row)
            for tx, log, row in db.execute(
                "SELECT tx,log,row FROM observed WHERE ts>=? AND ts<?", (first, end)
            )
        }
        for key, row in saved.items():
            if key not in rows or any(row[field] != value for field, value in rows[key].items()):
                raise ValueError("TRON event index changed a previously verified window")
        fresh = [(key, row) for key, row in rows.items() if key not in saved]
        for _, row in fresh:
            if receipt_status(api, row) != "match":
                raise ValueError("TRON event could not be verified against its confirmed receipt")
        observed_at = utc_now()
        next_cursor = max(cursor, end)
        with db:
            claimed = db.execute("UPDATE cursor SET next_ms=? WHERE id=1 AND next_ms=?",
                                 (next_cursor, cursor))
            if claimed.rowcount != 1:
                raise RuntimeError("TRON checkpoint changed while scanning")
            for (tx, log), row in fresh:
                obs_bal = fetch_tron_observed_balance(api, row["address"]) if row["event_type"] == "freezing" else ""
                record = {**row, "first_observed_at": observed_at,
                          "observation_mode": "incremental" if incremental else "backfill",
                          "observed_balance_raw": obs_bal}
                db.execute("INSERT INTO observed VALUES (?,?,?,?)",
                           (tx, log, row["timestamp_ms"], json.dumps(record, sort_keys=True)))
            db.execute("INSERT INTO windows VALUES (?,?,?,?)", (first, end, len(fresh), observed_at))
        cursor = next_cursor
        first = end
    return {"number": height, "timestamp_ms": timestamp, "hash": block_hash}


def export(db, output, api, head, error, last_success):
    start, cursor = db.execute("SELECT start_ms,next_ms FROM cursor").fetchone()
    rows = [json.loads(row) for (row,) in db.execute("SELECT row FROM observed ORDER BY ts,tx,log")]
    latencies = [
        datetime.fromisoformat(row["first_observed_at"]).timestamp() - row["timestamp_ms"] / 1000
        for row in rows if row["observation_mode"] == "incremental"
    ]
    write_csv(output / "events.csv", FIELDS, rows)
    summary = {
        "source_host": api.host, "start_ms": start, "covered_end_exclusive_ms": cursor,
        "solidified_head": head, "event_count": len(rows),
        "event_counts": dict(Counter(f'USDT/{row["event_type"]}' for row in rows)),
        "verified_windows": db.execute("SELECT COUNT(*) FROM windows").fetchone()[0],
        "last_poll_at": utc_now(), "last_successful_poll_at": last_success, "last_error": error,
        "incremental_confirmation_count": len(latencies),
        "median_incremental_confirmation_latency_seconds": median(latencies) if latencies else None,
        "mode": "confirmed_index_and_receipt",
    }
    write_json(output / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default=None)
    parser.add_argument("--interval", type=int, default=0, help="0 runs one poll and exits")
    parser.add_argument("--lag-seconds", type=int, default=120)
    parser.add_argument("--overlap-seconds", type=int, default=900)
    parser.add_argument("--window-hours", type=int, default=24)
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/tron-live")
    args = parser.parse_args()
    explicit_start = args.start is not None
    if args.start is None:
        args.start = default_start_utc()
    if args.interval < 0 or args.lag_seconds < 0 or args.overlap_seconds < 0 or args.window_hours < 1:
        parser.error("invalid polling settings")
    key = os.getenv("TRONGRID_API_KEY")
    api = Http(os.getenv("TRON_API_URL") or "https://api.trongrid.io",
               {"TRON-PRO-API-KEY": key} if key else None)
    args.output.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.output / "monitor.sqlite", timeout=30)) as db:
        initialize(db, millis(args.start), strict=explicit_start)
        head = None
        last_success = db.execute("SELECT MAX(checked_at) FROM windows").fetchone()[0]
        incremental = False
        while True:
            error = None
            try:
                head = scan(db, api, lag_ms=args.lag_seconds * 1000,
                            overlap_ms=args.overlap_seconds * 1000,
                            window_ms=args.window_hours * 3600 * 1000, incremental=incremental)
                last_success = utc_now()
                incremental = bool(args.interval)
            except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                error = str(exc)
                incremental = False
                print(f"TRON: {error}", file=sys.stderr, flush=True)
            summary = export(db, args.output, api, head, error, last_success)
            print(f'TRON through {summary["covered_end_exclusive_ms"]} ms UTC, '
                  f'{summary["event_count"]} observed events', flush=True)
            if not args.interval:
                return int(error is not None)
            sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
