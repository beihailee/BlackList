"""Measure 1-, 7-, and 30-day pre-freeze gross outgoing token transfers for all 189 OFAC-matched Ethereum freeze starts.

Queries native ERC-20 Transfer(from=target) logs on Ethereum mainnet directly via public RPC,
resolves exact block timestamps for all matched outgoing transfer blocks, and computes gross
outflow volumes and pre-freeze drain shares without making speculative exchange attributions.

Usage:
    python3 scripts/analyze_ofac_outflows.py
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
from statistics import median
import time
import urllib.request

from recon.observation import Http, ROOT, address, number, utc_now, write_csv, write_json

CORE_DIR = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20"
MATCH_DIR = ROOT / "data/recon/match_e7a32e2a4120dccb5d5cfe1edf360766"
OUT_DIR = ROOT / "data/observations/extensions"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CONTRACTS = {
    "USDT": "0xdac17f958d2ee523a2206206994597c13d831ec7",
    "USDC": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
}
# Conservative 30-day block lookback (30 days / ~11.5s = ~226k blocks; use 240,000 blocks to cover pre-Merge & post-Merge)
LOOKBACK_BLOCKS = 240_000
WINDOWS_SECONDS = {"1d": 86_400, "7d": 7 * 86_400, "30d": 30 * 86_400}


def parse_utc_ts(iso_str: str) -> int:
    return int(datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp())


def fetch_transfers_for_event(rpc: Http, item: dict) -> tuple[dict, list[dict]]:
    contract = CONTRACTS[item["token"]]
    padded = "0x" + "0" * 24 + item["address"][2:]
    to_blk = item["block_number"]
    from_blk = max(1, to_blk - LOOKBACK_BLOCKS)
    logs = rpc.rpc("eth_getLogs", [{
        "fromBlock": hex(from_blk),
        "toBlock": hex(to_blk),
        "address": contract,
        "topics": [TRANSFER_TOPIC, padded],
    }])
    filtered = []
    for log in logs:
        blk = number(log["blockNumber"])
        lidx = number(log["logIndex"])
        # Exclude transfers strictly after the freeze log within the freeze block
        if blk == to_blk and lidx >= item["log_index"]:
            continue
        raw_val = int((log.get("data") or "0x0").removeprefix("0x") or "0", 16)
        filtered.append({
            "block_number": blk,
            "log_index": lidx,
            "tx_hash": log["transactionHash"].lower(),
            "amount_raw": raw_val,
        })
    return item, filtered


def fetch_block_timestamps(url: str, blocks: list[int], batch_size: int = 40, workers: int = 4) -> dict[int, int]:
    unique_blocks = sorted(set(blocks))
    if not unique_blocks:
        return {}
    chunks = [unique_blocks[i : i + batch_size] for i in range(0, len(unique_blocks), batch_size)]

    def run_chunk(chunk: list[int]) -> dict[int, int]:
        calls = [
            {"jsonrpc": "2.0", "id": idx, "method": "eth_getBlockByNumber", "params": [hex(b), False]}
            for idx, b in enumerate(chunk)
        ]
        payload = json.dumps(calls).encode("utf-8")
        for attempt in range(4):
            try:
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json", "User-Agent": "BlackList-Research/1.0"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                by_id = {it["id"]: it for it in data}
                return {b: number(by_id[i]["result"]["timestamp"]) for i, b in enumerate(chunk)}
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError("Timestamp batch failed")

    ts_map: dict[int, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for partial in pool.map(run_chunk, chunks):
            ts_map.update(partial)
    return ts_map


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc", default=os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co"))
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--output", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    with (CORE_DIR / "events.csv").open(encoding="utf-8", newline="") as f:
        ev_by_id = {r["event_id"]: r for r in csv.DictReader(f)}
    with (MATCH_DIR / "matches.csv").open(encoding="utf-8", newline="") as f:
        matches = list(csv.DictReader(f))

    targets = []
    for m in matches:
        if m["match_layer"] == "ofac_sdn" and m["match_status"] == "matched":
            e = ev_by_id[m["event_id"]]
            if e["event_class"] == "freezing" and e["blacklist_transition"].lower() == "true":
                targets.append({
                    "event_id": e["event_id"],
                    "token": e["token_symbol"],
                    "address": address(e["affected_address"]),
                    "block_number": int(e["block_number"]),
                    "log_index": int(e["log_index"]),
                    "block_time_utc": e["block_time_utc"],
                    "freeze_ts": parse_utc_ts(e["block_time_utc"]),
                    "balance_at_freeze_raw": int(e["balance_pre_event_raw"] or 0),
                    "ofac_entity": m["matched_entity_name"],
                })

    print(f"Fetching 30-day pre-freeze Transfer(from=target) logs for {len(targets)} OFAC-matched episode starts...")
    rpc = Http(args.rpc)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        raw_results = list(pool.map(lambda it: fetch_transfers_for_event(rpc, it), targets))

    all_blocks = [t["block_number"] for _, transfers in raw_results for t in transfers]
    print(f"Found {sum(len(t) for _, t in raw_results):,} candidate outgoing transfers across {len(set(all_blocks)):,} unique blocks. Resolving block timestamps...")
    ts_map = fetch_block_timestamps(args.rpc, all_blocks)

    rows = []
    for item, transfers in raw_results:
        freeze_ts = item["freeze_ts"]
        sums = {w: 0 for w in WINDOWS_SECONDS}
        counts = {w: 0 for w in WINDOWS_SECONDS}
        for t in transfers:
            t_ts = ts_map[t["block_number"]]
            delta = freeze_ts - t_ts
            if delta < 0:
                continue
            for w, sec in WINDOWS_SECONDS.items():
                if delta <= sec:
                    sums[w] += t["amount_raw"]
                    counts[w] += 1
        bal = item["balance_at_freeze_raw"]
        denom_7d = sums["7d"] + bal
        drain_7d = round(sums["7d"] / denom_7d, 6) if denom_7d > 0 else ""
        rows.append({
            "event_id": item["event_id"],
            "token": item["token"],
            "address": item["address"],
            "block_number": item["block_number"],
            "block_time_utc": item["block_time_utc"],
            "ofac_entity": item["ofac_entity"],
            "balance_at_freeze_raw": bal,
            "outflow_1d_raw": sums["1d"],
            "outflow_1d_txs": counts["1d"],
            "outflow_7d_raw": sums["7d"],
            "outflow_7d_txs": counts["7d"],
            "outflow_30d_raw": sums["30d"],
            "outflow_30d_txs": counts["30d"],
            "pre_freeze_drain_share_7d": drain_7d,
        })

    args.output.mkdir(parents=True, exist_ok=True)
    fields = [
        "event_id", "token", "address", "block_number", "block_time_utc", "ofac_entity",
        "balance_at_freeze_raw", "outflow_1d_raw", "outflow_1d_txs",
        "outflow_7d_raw", "outflow_7d_txs", "outflow_30d_raw", "outflow_30d_txs",
        "pre_freeze_drain_share_7d",
    ]
    write_csv(args.output / "ofac_pre_freeze_outflows.csv", fields, rows)

    by_token = {}
    for token in ("USDT", "USDC"):
        sub = [r for r in rows if r["token"] == token]
        windows_stats = {}
        for w in ("1d", "7d", "30d"):
            col = f"outflow_{w}_raw"
            tot = sum(r[col] for r in sub)
            active = [r for r in sub if r[col] > 0]
            active_vals = [r[col] / 1e6 for r in active]
            windows_stats[w] = {
                "events_with_outflow": len(active),
                "outflow_event_share": round(len(active) / len(sub), 6) if sub else 0.0,
                "gross_outflow_total_token": str(Decimal(tot) / Decimal(10**6)),
                "gross_outflow_median_active_token": round(median(active_vals), 6) if active_vals else 0.0,
            }
        tot_bal = sum(r["balance_at_freeze_raw"] for r in sub)
        tot_7d = sum(r["outflow_7d_raw"] for r in sub)
        emptied_7d = sum(1 for r in sub if r["outflow_7d_raw"] > 0 and r["balance_at_freeze_raw"] == 0)
        by_token[token] = {
            "ofac_episode_starts": len(sub),
            "balance_at_freeze_total_token": str(Decimal(tot_bal) / Decimal(10**6)),
            "aggregate_7d_drain_share": round(tot_7d / (tot_7d + tot_bal), 6) if (tot_7d + tot_bal) > 0 else 0.0,
            "drained_to_zero_in_7d_count": emptied_7d,
            "windows": windows_stats,
        }

    summary = {
        "generated_at_utc": utc_now(),
        "rpc_host": urllib.request.urlsplit(args.rpc).netloc,
        "scope": "Gross outgoing ERC-20 token volume prior to freeze for all 189 OFAC-matched Ethereum episode starts (counterparty exchange attribution excluded due to missing dated labels)",
        "total_events": len(rows),
        "by_token": by_token,
    }
    write_json(args.output / "ofac_pre_freeze_outflows_summary.json", summary)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
