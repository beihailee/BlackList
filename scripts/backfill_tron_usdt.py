"""Collect confirmed Tron USDT blacklist logs with resumable time windows."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import sleep
from urllib.parse import urlencode

from recon.observation import Http, ROOT, address, number, write_csv, write_json

CONTRACT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
EVENTS = {"AddedBlackList": "freezing", "RemovedBlackList": "unfreezing"}
TOPICS = {
    "42e160154868087d6bfdc0ca23d96a1c1cfa32f1b72ba9ba27b69b98a0d819dc": "freezing",
    "d7e9ec6e6ecd65492dce6bf513cd6867560d49544421d0783ddf06e76c24470c": "unfreezing",
}
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
DAY_MS = 86_400_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1), start INTEGER, next INTEGER, cut INTEGER);
CREATE TABLE IF NOT EXISTS events(tx TEXT, idx INTEGER, ts INTEGER, row TEXT, PRIMARY KEY(tx, idx));
CREATE TABLE IF NOT EXISTS windows(start INTEGER PRIMARY KEY, end INTEGER, count INTEGER);
"""


def tron_address(value):
    if value.startswith("T"):
        integer = 0
        for char in value:
            integer = 58 * integer + ALPHABET.index(char)
        raw = integer.to_bytes((integer.bit_length() + 7) // 8, "big")
        payload, checksum = raw[:-4], raw[-4:]
        if len(payload) != 21 or payload[0] != 0x41 or hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != checksum:
            raise ValueError("Invalid TRON Base58Check address")
        return address(payload[1:].hex())
    raw = value.lower().removeprefix("0x")
    if len(raw) == 42 and raw.startswith("41"):
        raw = raw[2:]
    return address(raw)


def millis(text):
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("An explicit UTC offset is required")
    return int(parsed.timestamp() * 1000)


def events_for_window(api, first, end, cutoff, pace: float = 0.0):
    rows = {}
    for name, event in EVENTS.items():
        params = dict(event_name=name, only_confirmed="true", limit=200,
                      order_by="block_timestamp,asc", min_timestamp=first, max_timestamp=end - 1)
        cursors = set()
        while True:
            path = f"/v1/contracts/{CONTRACT}/events?" + urlencode(params)
            page = api.request(path)
            if page.get("success") is not True or not isinstance(page.get("data"), list):
                raise RuntimeError("TronGrid returned an invalid event page")
            for item in page["data"]:
                ts = number(item["block_timestamp"])
                block = number(item["block_number"])
                if (not first <= ts < end or block > cutoff or item.get("_unconfirmed")
                        or item["event_name"] != name or tron_address(item["contract_address"]) != tron_address(CONTRACT)):
                    raise ValueError("TronGrid event outside requested confirmed window")
                result = item["result"]
                user = result.get("0") or next((result[k] for k, kind in item.get("result_type", {}).items()
                                               if kind == "address" and k in result), None)
                key = item["transaction_id"].lower(), number(item["event_index"])
                if not user or not re.fullmatch(r"[0-9a-f]{64}", key[0]) or key[1] < 0:
                    raise ValueError("Malformed TRON event position or address")
                row = dict(chain="tron", token="USDT", event_type=event, transaction_hash=key[0],
                           log_index=key[1], block_number=block, timestamp_ms=ts,
                           address=tron_address(user), contract=CONTRACT)
                if key in rows and rows[key] != row:
                    raise ValueError("Conflicting TRON log keys")
                rows[key] = row
            cursor = page.get("meta", {}).get("fingerprint")
            if not cursor:
                break
            if cursor in cursors or not page["data"]:
                raise ValueError("TronGrid returned a non-progressing pagination cursor")
            cursors.add(cursor)
            params["fingerprint"] = cursor
            if pace:
                sleep(pace)
        if pace:
            sleep(pace)
    return rows


def receipt_status(api, event):
    receipt = api.request("/walletsolidity/gettransactioninfobyid", {"value": event["transaction_hash"]})
    if not receipt or "log" not in receipt:
        return "unverifiable"
    position = event["log_index"]
    logs = receipt["log"]
    if (receipt.get("id", event["transaction_hash"]).lower() != event["transaction_hash"]
            or number(receipt["blockNumber"]) != event["block_number"] or not 0 <= position < len(logs)):
        return "mismatch"
    log = logs[position]
    topics = [topic.lower().removeprefix("0x") for topic in log["topics"]]
    word = topics[1] if len(topics) > 1 else log["data"].removeprefix("0x")[:64]
    if (tron_address(log["address"]) == tron_address(CONTRACT) and topics
            and TOPICS.get(topics[0]) == event["event_type"]
            and len(word) == 64 and word[:24] == "0" * 24 and address(word[-40:]) == event["address"]):
        return "match"
    return "mismatch"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2020-06-16T04:39:08Z")
    parser.add_argument("--end", default="2026-11-13T07:44:48Z", help="Exclusive UTC end of history window")
    parser.add_argument("--window-days", type=int, default=30)
    parser.add_argument("--receipt-samples", type=int, default=12)
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/tron")
    args = parser.parse_args()
    lo, hi = millis(args.start), millis(args.end)
    if hi <= lo or args.window_days < 1 or args.receipt_samples < 0:
        parser.error("invalid history window or sample count")
    key = os.getenv("TRONGRID_API_KEY")
    api = Http(os.getenv("TRON_API_URL") or "https://api.trongrid.io", {"TRON-PRO-API-KEY": key} if key else None)
    args.output.mkdir(parents=True, exist_ok=True)
    error = None
    with sqlite3.connect(args.output / "events.sqlite", timeout=30) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT OR IGNORE INTO settings VALUES (1,?,?,?)", (lo, lo, hi))
        start, cursor, end = db.execute("SELECT start,next,cut FROM settings").fetchone()
        if (start, end) != (lo, hi):
            parser.error("use another output directory for a different fixed observation window")
        try:
            solid = api.request("/walletsolidity/getnowblock")["block_header"]["raw_data"]
            if hi > number(solid["timestamp"]) + 1:
                raise ValueError("The requested time range exceeds the solidified head")
            head = number(solid["number"])
            while cursor < hi:
                window_end = min(cursor + args.window_days * DAY_MS, hi)
                events = events_for_window(api, cursor, window_end, head)
                with db:
                    claimed = db.execute("UPDATE settings SET next=? WHERE id=1 AND next=?", (window_end, cursor))
                    if claimed.rowcount:
                        db.executemany("INSERT INTO events VALUES (?,?,?,?)",
                            ((tx, idx, row["timestamp_ms"], json.dumps(row, sort_keys=True))
                             for (tx, idx), row in events.items()))
                        db.execute("INSERT INTO windows VALUES (?,?,?)", (cursor, window_end, len(events)))
                cursor = db.execute("SELECT next FROM settings").fetchone()[0]
                print(f"Tron covered through {datetime.fromtimestamp(cursor / 1000, timezone.utc).isoformat()}", flush=True)
        except (OSError, RuntimeError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            error = str(exc)
        rows = [json.loads(row[0]) for row in db.execute("SELECT row FROM events ORDER BY ts,tx,idx")]
        samples = []
        if rows and not error:
            for tier, event_type in enumerate(EVENTS.values()):
                group = [row for row in rows if row["event_type"] == event_type]
                per_type = args.receipt_samples // len(EVENTS)
                remainder = args.receipt_samples % len(EVENTS)
                count = min(len(group), per_type + (tier < remainder))
                for i in range(count):
                    row = group[i * len(group) // count]
                    try:
                        status = receipt_status(api, row)
                    except (RuntimeError, OSError, ValueError):
                        status = "unverifiable"
                    samples.append({**row, "status": status})
        fields = "chain token event_type transaction_hash log_index block_number timestamp_ms address contract".split()
        write_csv(args.output / "events.csv", fields, rows)
        write_csv(args.output / "receipt_sample.csv", [*fields, "status"], samples)
        write_json(args.output / "summary.json", {
            "chain": "tron", "token": "USDT", "source_host": api.host, "start_ms": lo,
            "requested_end_exclusive_ms": hi, "covered_end_exclusive_ms": cursor,
            "complete_requested_window": cursor == hi, "event_count": len(rows),
            "event_counts": dict(Counter(row["event_type"] for row in rows)),
            "first_event_block": min((row["block_number"] for row in rows), default=None),
            "last_event_block": max((row["block_number"] for row in rows), default=None),
            "receipt_checks": dict(Counter(row["status"] for row in samples)), "error": error,
        })
    return int(bool(error) or any(row["status"] == "mismatch" for row in samples))


if __name__ == "__main__":
    raise SystemExit(main())
