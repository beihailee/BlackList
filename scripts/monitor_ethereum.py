"""Monitor finalized Ethereum blacklist logs and reconcile two RPC providers."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
from statistics import median
import sys
from time import sleep
from time import monotonic, sleep

from recon.observation import Http, ROOT, address, json_file, number, utc_now, write_csv, write_json

START = json_file(ROOT / "config/study_scope.json")["study_cutoff_block"] + 1
ROLLING_CHECKPOINT = ROOT / "data/observations/archive/rolling_checkpoint.json"
BALANCE_OF_SELECTOR = "0x70a08231"


def default_start_block():
    if ROLLING_CHECKPOINT.is_file():
        try:
            cp = json_file(ROLLING_CHECKPOINT)
            if cp.get("ethereum_next_block"):
                return max(START, int(cp["ethereum_next_block"]))
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return START


def fetch_observed_balance(rpc, contract, wallet):
    try:
        data = BALANCE_OF_SELECTOR + "0" * 24 + address(wallet)[2:]
        res = rpc.rpc("eth_call", [{"to": contract, "data": data}, "latest"])
        clean = (res or "").removeprefix("0x")
        return str(int(clean, 16)) if clean else ""
    except Exception:
        return ""
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), start INTEGER, next INTEGER);
CREATE TABLE IF NOT EXISTS events (
    block INTEGER, tx TEXT, log INTEGER, row TEXT, PRIMARY KEY (tx, log)
);
CREATE TABLE IF NOT EXISTS checks (
    start INTEGER, end INTEGER, checked_at TEXT, status TEXT, common INTEGER,
    primary_only INTEGER, reference_only INTEGER, conflicting INTEGER, detail TEXT,
    attempted_at TEXT
);
"""
# Stable event evidence excludes provider-specific response metadata.
def fetch_logs(rpc, first, last, contracts):
    args = {"fromBlock": hex(first), "toBlock": hex(last), "address": list(contracts),
            "topics": [sorted({topic for _, topics in contracts.values() for topic in topics})]}
    records = {}
    logs = rpc.rpc("eth_getLogs", [args])
    for log in logs:
        block = number(log["blockNumber"])
        contract = address(log["address"])
        topics = [topic.lower() for topic in log["topics"]]
        token, event_types = contracts[contract]
        if not first <= block <= last or log.get("removed") or topics[0] not in event_types:
            raise ValueError("Provider returned a log outside the requested filter")
        event = event_types[topics[0]]
        data = log["data"].removeprefix("0x").lower()
        word = topics[1].removeprefix("0x") if len(topics) > 1 else data[:64]
        if len(word) != 64 or word[:24] != "0" * 24:
            raise ValueError("Malformed blacklist address word")
        row = {
            "chain": "ethereum", "token": token, "event_type": event,
            "block_number": block, "block_hash": log["blockHash"].lower(),
            "transaction_hash": log["transactionHash"].lower(),
            "log_index": number(log["logIndex"]), "contract": contract,
            "address": address(word[-40:]), "topics": topics, "data": data,
        }
        key = row["transaction_hash"], row["log_index"]
        if key in records:
            raise ValueError("Provider returned a duplicate log")
        records[key] = row
    return records


def compare(primary, reference):
    shared = primary.keys() & reference.keys()
    conflicting = {key for key in shared if primary[key] != reference[key]}
    return shared - conflicting, {
        "primary_only": [primary[key] for key in sorted(primary.keys() - reference.keys())],
        "reference_only": [reference[key] for key in sorted(reference.keys() - primary.keys())],
        "conflicting": [{"primary": primary[key], "reference": reference[key]} for key in sorted(conflicting)],
    }


def default_chunk():
    """eth_getLogs range: public reference providers often cap at 100-2000 blocks."""
    try:
        value = int(os.getenv("ETH_MONITOR_CHUNK", "2000"))
    except ValueError:
        return 2000
    return value if value > 0 else 2000


def initialize(db, start, strict=True):
    """Prepare the checkpoint table and return the stored start block."""
    db.executescript(SCHEMA)
    with db:
        db.execute("INSERT OR IGNORE INTO settings VALUES (1,?,?)", (start, start))
        stored = db.execute("SELECT start FROM settings").fetchone()[0]
        if stored != start:
            if strict:
                raise ValueError("use a different output directory for a different initial block")
            print(f"Ethereum: resume existing checkpoint (stored start={stored}, default={start})",
                  file=sys.stderr, flush=True)
        return stored


def scan(db, primary, reference, args, contracts, live):
    for rpc in (primary, reference):
        if number(rpc.rpc("eth_chainId", [])) != 1:
            raise ValueError("Ethereum mainnet is required for both RPC providers")
    heads = [rpc.rpc("eth_getBlockByNumber", ["finalized", False]) for rpc in (primary, reference)]
    stop = min(number(h["number"]) for h in heads)
    if args.to_block is not None:
        stop = min(stop, args.to_block)
    while True:
        first = db.execute("SELECT next FROM settings").fetchone()[0]
        if first > stop:
            return
        last = min(stop, first + args.chunk - 1)
        attempted_at = utc_now()
        # Compare the terminal block hash even when the interval has no logs.
        tip1 = primary.rpc("eth_getBlockByNumber", [hex(last), False])
        tip2 = reference.rpc("eth_getBlockByNumber", [hex(last), False])
        if tip1["hash"].lower() != tip2["hash"].lower():
            common, differences = set(), dict(primary_only=[], reference_only=[], conflicting=[])
            detail = {"block_hashes": [tip1["hash"], tip2["hash"]]}
        else:
            a = fetch_logs(primary, first, last, contracts)
            b = fetch_logs(reference, first, last, contracts)
            common, differences = compare(a, b)
            detail = dict(differences)
        detail["providers"] = [primary.host, reference.host]
        if "block_hashes" not in detail:
            detail["last_block_timestamp"] = number(tip1["timestamp"])
        counts = [len(value) for value in differences.values()]
        status = "mismatch" if "block_hashes" in detail or any(counts) else "match"
        checked_at = utc_now()
        rows = []
        if status == "match":
            # Fetch timestamps only for distinct blocks carrying agreed logs.
            timestamps = {last: tip1}
            agreed = []
            for key in sorted(common):
                event = a[key]
                height = event["block_number"]
                if height not in timestamps:
                    timestamps[height] = primary.rpc("eth_getBlockByNumber", [hex(height), False])
                header = timestamps[height]
                if header["hash"].lower() != event["block_hash"]:
                    raise ValueError("Log and block header disagree")
                event["block_timestamp"] = number(header["timestamp"])
                agreed.append(event)
            checked_at = utc_now()
            for event in agreed:
                event["first_observed_at"] = checked_at
                event["observation_mode"] = "incremental" if live else "backfill"
                event["observed_balance_raw"] = (
                    fetch_observed_balance(primary, event["contract"], event["address"])
                    if event["event_type"] == "freezing" else ""
                )
                rows.append((event["block_number"], event["transaction_hash"], event["log_index"],
                             json.dumps(event, sort_keys=True)))
        with db:
            claimed = db.execute("UPDATE settings SET next=? WHERE id=1 AND next=?",
                                 (last + 1 if status == "match" else first, first))
            if not claimed.rowcount:
                continue
            db.executemany("INSERT INTO events VALUES (?,?,?,?)", rows)
            db.execute("INSERT INTO checks VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (first, last, checked_at, status, len(common), *counts, json.dumps(detail), attempted_at))
        if status == "mismatch":
            raise ValueError(f"Providers disagree on {first}–{last}; saved evidence, will retry this range")


def export(db, output, args, primary, reference, error, last_success):
    first, next_block = db.execute("SELECT start, next FROM settings").fetchone()
    checks = db.execute("SELECT * FROM checks ORDER BY rowid").fetchall()
    events = [json.loads(row[0]) for row in db.execute("SELECT row FROM events ORDER BY block, log")]
    fields = ("chain token event_type block_number block_hash transaction_hash log_index "
              "contract address block_timestamp first_observed_at observation_mode observed_balance_raw").split()
    write_csv(output / "events.csv", fields, events)
    names = ("from_block to_block checked_at status common primary_only reference_only "
             "conflicting detail attempted_at").split()
    write_csv(output / "checks.csv", names, (dict(zip(names, row)) for row in checks))
    latencies = [datetime.fromisoformat(e["first_observed_at"]).timestamp() - e["block_timestamp"]
                 for e in events if e.get("observation_mode") == "incremental"]
    def log_key(row):
        return row["transaction_hash"], row["log_index"]

    accepted = {log_key(e) for e in events}
    reference_only = {log_key(e) for check in checks if check[3] == "mismatch"
                      for e in json.loads(check[8]).get("reference_only", [])}
    boundary_time = next((json.loads(c[8]).get("last_block_timestamp") for c in reversed(checks)
                          if c[3] == "match" and c[1] == next_block - 1), None)
    write_json(output / "summary.json", {
        "primary_host": primary.host, "reference_host": reference.host, "start_block": first,
        "verified_through_block": next_block - 1 if next_block > first else None,
        "verified_through_timestamp": boundary_time,
        "requested_end_block": args.to_block, "event_count": len(events),
        "event_counts": dict(Counter(f'{e["token"]}/{e["event_type"]}' for e in events)),
        "verified_windows": sum(c[3] == "match" for c in checks),
        "mismatch_attempts": sum(c[3] == "mismatch" for c in checks),
        "reference_only_events_later_verified": len(accepted & reference_only),
        "reconciled_windows": len({c[0] for c in checks if c[3] == "mismatch" and c[0] < next_block}),
        "last_poll_at": utc_now(), "last_successful_poll_at": last_success, "last_error": error,
        "incremental_confirmation_count": len(latencies),
        "median_incremental_confirmation_latency_seconds": median(latencies) if latencies else None,
        "mode": "finalized_logs", "first_observed_at_basis": "time of first successful dual-source verification",
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-block", type=int, default=None)
    parser.add_argument("--to-block", type=int)
    parser.add_argument("--chunk", type=int, default=None,
                        help="默认读 ETH_MONITOR_CHUNK，未设置时 2000")
    parser.add_argument("--interval", type=int, default=0, help="Seconds between polls; 0 runs once")
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/ethereum")
    parser.add_argument("--duration-hours", type=float, help="Stop polling after this many hours")
    args = parser.parse_args()
    explicit_from = args.from_block is not None
    if args.from_block is None:
        args.from_block = default_start_block()
    if args.chunk is None:
        args.chunk = default_chunk()
    if min(args.from_block, args.chunk) < 1 or args.interval < 0 or (args.to_block is not None and args.to_block < args.from_block):
        parser.error("invalid range, chunk, or interval")
    if args.duration_hours is not None and not (0 < args.duration_hours < float("inf") and args.interval):
        parser.error("a positive duration requires periodic polling")
    primary = Http(os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co"))
    reference = Http(os.getenv("ETH_MONITOR_REFERENCE_RPC", "https://rpc.mevblocker.io"))
    if primary.host == reference.host:
        parser.error("use different providers for independent retrieval")
    tokens = json_file(ROOT / "config/contracts.json")["tokens"]
    contracts = {address(cfg["contract"]): (token, {e["topic0"]: name for name, e in cfg["events"].items()})
                 for token, cfg in tokens.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(args.output / "monitor.sqlite", timeout=30) as db:
        try:
            args.from_block = initialize(db, args.from_block, strict=explicit_from)
        except ValueError as exc:
            parser.error(str(exc))
        live = False
        last_success = db.execute("SELECT MAX(checked_at) FROM checks WHERE status='match'").fetchone()[0]
        deadline = monotonic() + args.duration_hours * 3600 if args.duration_hours else float("inf")
        while True:
            error = None
            try:
                scan(db, primary, reference, args, contracts, live)
                live = bool(args.interval)
                last_success = utc_now()
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                live = False
                error = str(exc)
                print(error, file=sys.stderr)
                if not args.interval:
                    return 1
            finally:
                export(db, args.output, args, primary, reference, error, last_success)
            print((args.output / "summary.json").read_text(), flush=True)
            if not args.interval:
                return 0
            remaining = deadline - monotonic()
            if remaining <= 0:
                return 0
            sleep(min(args.interval, remaining))
            if monotonic() >= deadline:
                return 0


if __name__ == "__main__":
    raise SystemExit(main())
