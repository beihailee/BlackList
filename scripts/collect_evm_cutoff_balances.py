#!/usr/bin/env python3
"""Collect cutoff balances for EVM USDC blacklist addresses via Alchemy.

Reads the Dune-imported per-chain events, reconstructs the blacklist state at
the cutoff from the event sequence, finds the last block strictly before the
cutoff timestamp, and calls ``balanceOf`` at that block. Requires an archive
endpoint in ``<CHAIN>_ARCHIVE_RPC_URL`` (Alchemy free tier works).

Usage:
    set -a; source .env; set +a
    python3 scripts/collect_evm_cutoff_balances.py --chain base
    python3 scripts/collect_evm_cutoff_balances.py --chain arbitrum
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from time import sleep

from recon.observation import Http, ROOT, json_file, utc_now, write_csv, write_json

CONFIG = ROOT / "config/chains.json"
BALANCE_OF = "0x70a08231"
FIELDS = (
    "chain chain_id token address balance_block balance_time_utc "
    "balance_raw balance_token status missing_reason"
).split()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_utc(text: str) -> int:
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())


def iso(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


def rpc_call(rpc: Http, method: str, params: list, pace: float = 0.05, attempts: int = 6):
    for attempt in range(attempts):
        sleep(pace)
        try:
            return rpc.rpc(method, params)
        except RuntimeError as exc:
            text = str(exc)
            if "HTTP 429" in text or "HTTP 503" in text or "HTTP 502" in text:
                sleep(min(30, 2 ** attempt))
                continue
            raise
    raise RuntimeError(f"{method}: endpoint kept throttling")


def block_at_or_after(rpc: Http, timestamp: int, head: int, pace: float) -> int:
    low, high = 0, head
    while low < high:
        middle = (low + high) // 2
        block = rpc_call(rpc, "eth_getBlockByNumber", [hex(middle), False], pace)
        if int(block["timestamp"], 16) < timestamp:
            low = middle + 1
        else:
            high = middle
    return low


def state_at_cutoff(events: list[dict]) -> dict[str, str]:
    """Last transition per address from the event sequence (freezing/unfreezing)."""
    state: dict[str, str] = {}
    for row in sorted(events, key=lambda r: (int(r["block_number"]), int(r["log_index"]))):
        if row["event_type"] not in {"freezing", "unfreezing"}:
            continue
        state[row["address"].lower()] = row["event_type"]
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chain", required=True, choices=sorted(json_file(CONFIG)))
    parser.add_argument("--cutoff", default="2026-10-01T00:00:00Z")
    parser.add_argument("--events", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--pace", type=float, default=0.05)
    parser.add_argument("--limit", type=int, default=0, help="debug only: cap addresses")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    chain = json_file(CONFIG)[args.chain]
    url = os.getenv(chain.get("archive_rpc_env", ""), "") or os.getenv(chain["rpc_env"], "") or chain["rpc"]
    if not url:
        raise SystemExit(f"{chain['rpc_env']} / {chain.get('archive_rpc_env')} not set")
    rpc = Http(url, headers={"User-Agent": "Mozilla/5.0 (BlackListResearch/1.0)"})
    head = int(rpc_call(rpc, "eth_blockNumber", [], args.pace), 16)
    cutoff_ts = parse_utc(args.cutoff)
    cutoff_block = block_at_or_after(rpc, cutoff_ts, head, args.pace) - 1
    cutoff_header = rpc_call(rpc, "eth_getBlockByNumber", [hex(cutoff_block), False], args.pace)

    events_path = args.events or (ROOT / "data/observations" / args.chain / "events.csv")
    with events_path.open(encoding="utf-8") as stream:
        import csv
        events = list(csv.DictReader(stream))
    state = state_at_cutoff(events)
    active = sorted(address for address, value in state.items() if value == "freezing")
    if args.limit:
        active = active[: args.limit]
    print(f"{args.chain}: head={head} cutoff_block={cutoff_block} active_addresses={len(active)}", flush=True)

    output = args.output or (ROOT / "data/observations" / args.chain)
    output.mkdir(parents=True, exist_ok=True)
    balance_time = iso(int(cutoff_header["timestamp"], 16))

    def fetch(address: str) -> dict:
        data = BALANCE_OF + "0" * 24 + address.removeprefix("0x")
        try:
            raw = rpc_call(rpc, "eth_call", [{"to": chain["contract"], "data": data}, hex(cutoff_block)], args.pace)
            clean = (raw or "").removeprefix("0x")
            value = int(clean, 16) if clean else 0
            return {
                "chain": args.chain, "chain_id": str(chain["chain_id"]), "token": chain["token"],
                "address": address, "balance_block": str(cutoff_block),
                "balance_time_utc": balance_time, "balance_raw": str(value),
                "balance_token": format(Decimal(value) / (Decimal(10) ** chain["decimals"]), "f"),
                "status": "complete", "missing_reason": "",
            }
        except Exception as exc:
            return {
                "chain": args.chain, "chain_id": str(chain["chain_id"]), "token": chain["token"],
                "address": address, "balance_block": str(cutoff_block),
                "balance_time_utc": balance_time, "balance_raw": "", "balance_token": "",
                "status": "unavailable", "missing_reason": f"rpc_error: {type(exc).__name__}",
            }

    rows = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(fetch, address): address for address in active}
        for index, future in enumerate(as_completed(futures), start=1):
            rows.append(future.result())
            if index % 50 == 0 or index == len(active):
                print(f"  {index}/{len(active)}", flush=True)
    rows.sort(key=lambda row: row["address"])

    balances_path = output / "cutoff_balances.csv"
    write_csv(balances_path, FIELDS, rows)
    complete = [row for row in rows if row["status"] == "complete"]
    summary = {
        "chain": args.chain,
        "chain_id": chain["chain_id"],
        "token": chain["token"],
        "contract": chain["contract"],
        "cutoff": args.cutoff,
        "cutoff_block": cutoff_block,
        "cutoff_block_time_utc": iso(int(cutoff_header["timestamp"], 16)),
        "addresses": len(rows),
        "complete": len(complete),
        "unavailable": len(rows) - len(complete),
        "zero_balance": sum(1 for row in complete if row["balance_raw"] == "0"),
        "total_token": format(sum((Decimal(row["balance_token"]) for row in complete), Decimal(0)), "f"),
        "events_input": str(events_path),
        "events_sha256": sha256(events_path),
        "balances_sha256": sha256(balances_path),
        "rpc_host": rpc.host,
        "generated_at_utc": utc_now(),
    }
    write_json(output / "cutoff_balances_summary.json", summary)
    write_json(output / "cutoff_balances_manifest.json", {
        **summary,
        "source": {"kind": "alchemy_archive_eth_call", "host": rpc.host,
                   "archive_rpc_env": chain.get("archive_rpc_env", "")},
    })
    print(summary)


if __name__ == "__main__":
    sys.exit(main())
