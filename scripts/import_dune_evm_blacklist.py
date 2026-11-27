#!/usr/bin/env python3
"""Import Base/Arbitrum USDC blacklist logs exported from Dune into observations.

Input is the CSV returned by the Dune query that reads ``base.logs`` /
``arbitrum.logs`` (topic0 = Blacklisted / UnBlacklisted). Dune exposes the
20-byte blacklisted address inside ``topic1``; this script decodes it and writes
the same per-chain layout as ``backfill_evm_usdc.py`` so downstream analyses and
the dashboard can consume it offline.

Usage:
    python3 scripts/import_dune_evm_blacklist.py \
        --input ../dune/base_arbitrum_usdc_blacklist_events.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from recon.observation import ROOT, json_file, utc_now, write_csv, write_json

CHAINS = ROOT / "config/chains.json"
FIELDS = (
    "chain chain_id token contract event_type address block_number block_hash "
    "block_time_utc transaction_hash log_index topics data source_rpc host"
).split()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_time(value: str) -> str:
    text = value.strip().replace(" UTC", "").replace("+00:00", "")
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    raise ValueError(f"unrecognized block_time: {value!r}")


def parse_number(value: str) -> int:
    text = value.strip()
    if re.fullmatch(r"\d+", text):
        return int(text)
    return int(Decimal(text))


def decode_topic_address(topic: str) -> str:
    word = topic.lower().removeprefix("0x")
    if len(word) != 64 or word[:24] != "0" * 24:
        raise ValueError(f"malformed address topic: {topic!r}")
    return "0x" + word[-40:]


def import_events(input_path: Path, output_root: Path, query_url: str, execution_id: str) -> dict:
    chains = json_file(CHAINS)
    rows_by_chain: dict[str, list[dict]] = {}
    with input_path.open(encoding="utf-8-sig", newline="") as stream:
        for line, raw in enumerate(csv.DictReader(stream), start=2):
            chain = str(raw.get("chain", "")).strip().lower()
            if chain not in chains:
                raise ValueError(f"line {line}: unknown chain {chain!r}")
            config = chains[chain]
            contract = str(raw["contract_address"]).strip().lower()
            if contract != config["contract"].lower():
                raise ValueError(f"line {line}: contract differs from config")
            topic0 = str(raw["topic0"]).strip().lower()
            event_type = next((name for name, topic in config["topics"].items() if topic == topic0), None)
            if event_type is None:
                raise ValueError(f"line {line}: unknown topic0 {topic0}")
            topic1 = str(raw["topic1"]).strip().lower()
            row = {
                "chain": chain,
                "chain_id": str(config["chain_id"]),
                "token": config["token"],
                "contract": contract,
                "event_type": event_type,
                "address": decode_topic_address(topic1),
                "block_number": str(parse_number(raw["block_number"])),
                "block_hash": str(raw["block_hash"]).strip().lower(),
                "block_time_utc": parse_time(raw["block_time"]),
                "transaction_hash": str(raw["tx_hash"]).strip().lower(),
                "log_index": str(parse_number(raw["log_index"])),
                "topics": json.dumps([topic0, topic1], separators=(",", ":")),
                "data": "0x",
                "source_rpc": query_url,
                "host": "dune.com",
            }
            rows_by_chain.setdefault(chain, []).append(row)

    summary = {
        "schema_version": "dune_evm_usdc_observation.v1",
        "input": str(input_path),
        "input_sha256": sha256(input_path),
        "query_url": query_url,
        "execution_id": execution_id,
        "generated_at_utc": utc_now(),
        "chains": {},
    }
    for chain, rows in sorted(rows_by_chain.items()):
        rows.sort(key=lambda row: (int(row["block_number"]), int(row["log_index"])))
        output = output_root / chain
        output.mkdir(parents=True, exist_ok=True)
        events_path = output / "events.csv"
        write_csv(events_path, FIELDS, rows)
        counts: dict[str, int] = {}
        for row in rows:
            counts[row["event_type"]] = counts.get(row["event_type"], 0) + 1
        chain_summary = {
            "chain": chain,
            "chain_id": chains[chain]["chain_id"],
            "token": chains[chain]["token"],
            "contract": chains[chain]["contract"],
            "events": len(rows),
            "event_counts": counts,
            "unique_addresses": len({row["address"] for row in rows}),
            "first_block": min(int(row["block_number"]) for row in rows) if rows else None,
            "last_block": max(int(row["block_number"]) for row in rows) if rows else None,
            "first_time_utc": min(row["block_time_utc"] for row in rows) if rows else None,
            "last_time_utc": max(row["block_time_utc"] for row in rows) if rows else None,
        }
        write_json(output / "summary.json", chain_summary)
        write_json(output / "manifest.json", {
            **chain_summary,
            "events_sha256": sha256(events_path),
            "source": {"kind": "dune_logs_query", "url": query_url, "execution_id": execution_id,
                       "input_sha256": sha256(input_path)},
            "generated_at_utc": utc_now(),
        })
        summary["chains"][chain] = chain_summary
    write_json(output_root / "dune-import-summary.json", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=ROOT / "data/observations")
    parser.add_argument("--query-url", default="https://dune.com/queries/9201743")
    parser.add_argument("--execution-id", default="01M8E8GG30M310Z1X34FWE332H")
    args = parser.parse_args()
    summary = import_events(args.input, args.output_root, args.query_url, args.execution_id)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
