"""Measure 1-day (24h) and 7-day pre-freeze gross outgoing transfers for high-impact non-OFAC freezes.

Contrasts the slow-moving OFAC-sanctioned subset (189 starts, ~0 outflow in 24h) against
high-value and emergency non-OFAC freezes—specifically the 2026-10-29 $2.01B freeze cluster
(including Binance's disclosed wallet 0x28c6...1d60) and the top non-OFAC high-value freezes.

Usage:
    python3 scripts/analyze_high_impact_outflows.py
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import time

from recon.observation import Http, ROOT, address, number, utc_now, write_csv, write_json

CORE_DIR = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20"
MATCH_DIR = ROOT / "data/recon/match_e7a32e2a4120dccb5d5cfe1edf360766"
OUT_DIR = ROOT / "data/observations/extensions"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CONTRACTS = {
    "USDT": "0xdac17f958d2ee523a2206206994597c13d831ec7",
    "USDC": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
}
BLOCKS_1D = 7_200
BLOCKS_7D = 50_400


def parse_ts(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp())


def get_logs_paged(rpc: Http, contract: str, padded_from: str, start_blk: int, end_blk: int, freeze_log_index: int) -> tuple[list[dict], bool]:
    """Fetch Transfer(from=addr) logs; split range automatically if RPC returns >10k log limit."""
    stack = [(start_blk, end_blk)]
    collected = []
    truncated = False
    calls = 0
    while stack:
        lo, hi = stack.pop()
        calls += 1
        if calls > 16:
            truncated = True
            break
        try:
            logs = rpc.rpc("eth_getLogs", [{
                "fromBlock": hex(lo),
                "toBlock": hex(hi),
                "address": contract,
                "topics": [TRANSFER_TOPIC, padded_from],
            }])
            for log in logs:
                blk = number(log["blockNumber"])
                lidx = number(log["logIndex"])
                if blk == end_blk and lidx >= freeze_log_index:
                    continue
                val = int((log.get("data") or "0x0").removeprefix("0x") or "0", 16)
                collected.append({"block_number": blk, "log_index": lidx, "amount_raw": val})
        except Exception:
            if hi - lo <= 300:
                truncated = True
                continue
            mid = (lo + hi) // 2
            stack.append((lo, mid))
            stack.append((mid + 1, hi))
        time.sleep(0.08)
    return collected, truncated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc", default=os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co"))
    parser.add_argument("--output", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    with (CORE_DIR / "events.csv").open(encoding="utf-8", newline="") as f:
        events = list(csv.DictReader(f))
    with (MATCH_DIR / "matches.csv").open(encoding="utf-8", newline="") as f:
        ofac_ids = {
            m["event_id"] for m in csv.DictReader(f)
            if m["match_layer"] == "ofac_sdn" and m["match_status"] == "matched"
        }

    starts = [
        e for e in events
        if e["event_class"] == "freezing" and e["blacklist_transition"].lower() == "true"
    ]
    # Cohort 1: Full 2026-10-29 emergency cluster (13 starts, $2.01B)
    oct29 = [e for e in starts if e["block_time_utc"].startswith("2026-10-29")]
    oct29_ids = {e["event_id"] for e in oct29}
    # Cohort 2: Top 12 other non-OFAC high-value freezes by D1 balance
    other_non_ofac = sorted(
        [e for e in starts if e["event_id"] not in ofac_ids and e["event_id"] not in oct29_ids],
        key=lambda e: int(e["balance_pre_event_raw"] or 0),
        reverse=True,
    )[:12]

    selected = [(e, "oct29_2026_cluster") for e in oct29] + [(e, "top_non_ofac_high_value") for e in other_non_ofac]
    rpc = Http(args.rpc)
    rows = []
    for e, cohort in selected:
        tok = e["token_symbol"]
        addr = address(e["affected_address"])
        blk = int(e["block_number"])
        lidx = int(e["log_index"])
        padded = "0x" + "0" * 24 + addr[2:]
        is_binance_hot = addr == "0x28c6c06298d514db089934071355e5743bf21d60"

        # Always scan exact 1-day (~7,200 blocks); scan 7-day (~50,400 blocks) unless ultra-high-frequency exchange hot wallet
        logs_1d, trunc_1d = get_logs_paged(rpc, CONTRACTS[tok], padded, max(1, blk - BLOCKS_1D), blk, lidx)
        out_1d = sum(x["amount_raw"] for x in logs_1d)

        if is_binance_hot:
            out_7d, txs_7d, trunc_7d = out_1d, len(logs_1d), True
        else:
            logs_7d, trunc_7d = get_logs_paged(rpc, CONTRACTS[tok], padded, max(1, blk - BLOCKS_7D), blk, lidx)
            out_7d, txs_7d = sum(x["amount_raw"] for x in logs_7d), len(logs_7d)

        bal = int(e["balance_pre_event_raw"] or 0)
        rows.append({
            "cohort": cohort,
            "event_id": e["event_id"],
            "token": tok,
            "address": addr,
            "block_number": blk,
            "block_time_utc": e["block_time_utc"],
            "balance_at_freeze_raw": bal,
            "outflow_1d_raw": out_1d,
            "outflow_1d_txs": len(logs_1d),
            "outflow_1d_truncated": trunc_1d,
            "outflow_7d_raw": out_7d,
            "outflow_7d_txs": txs_7d,
            "outflow_7d_truncated": trunc_7d,
        })

    args.output.mkdir(parents=True, exist_ok=True)
    fields = [
        "cohort", "event_id", "token", "address", "block_number", "block_time_utc",
        "balance_at_freeze_raw", "outflow_1d_raw", "outflow_1d_txs", "outflow_1d_truncated",
        "outflow_7d_raw", "outflow_7d_txs", "outflow_7d_truncated",
    ]
    write_csv(args.output / "high_impact_pre_freeze_outflows.csv", fields, rows)

    def summarize(sub: list[dict]) -> dict:
        tot_bal = sum(r["balance_at_freeze_raw"] for r in sub)
        tot_1d = sum(r["outflow_1d_raw"] for r in sub)
        tot_7d = sum(r["outflow_7d_raw"] for r in sub)
        act_1d = sum(1 for r in sub if r["outflow_1d_raw"] > 0)
        act_7d = sum(1 for r in sub if r["outflow_7d_raw"] > 0)
        return {
            "events": len(sub),
            "balance_at_freeze_total_token": str(Decimal(tot_bal) / Decimal(10**6)),
            "events_with_1d_outflow": act_1d,
            "outflow_1d_share": round(act_1d / len(sub), 6) if sub else 0.0,
            "outflow_1d_total_token": str(Decimal(tot_1d) / Decimal(10**6)),
            "events_with_7d_outflow": act_7d,
            "outflow_7d_share": round(act_7d / len(sub), 6) if sub else 0.0,
            "outflow_7d_total_token": str(Decimal(tot_7d) / Decimal(10**6)),
        }

    oct29_rows = [r for r in rows if r["cohort"] == "oct29_2026_cluster"]
    top_rows = [r for r in rows if r["cohort"] == "top_non_ofac_high_value"]
    summary = {
        "generated_at_utc": utc_now(),
        "rpc_host": rpc.host,
        "cohorts": {
            "oct29_2026_cluster": summarize(oct29_rows),
            "top_non_ofac_high_value": summarize(top_rows),
            "combined_high_impact": summarize(rows),
        },
        "top_events": [
            {
                "cohort": r["cohort"],
                "token": r["token"],
                "address": r["address"],
                "block_time_utc": r["block_time_utc"],
                "balance_at_freeze_token": str(Decimal(r["balance_at_freeze_raw"]) / Decimal(10**6)),
                "outflow_1d_token": str(Decimal(r["outflow_1d_raw"]) / Decimal(10**6)),
                "outflow_1d_txs": r["outflow_1d_txs"],
                "outflow_7d_token": str(Decimal(r["outflow_7d_raw"]) / Decimal(10**6)),
                "truncated_7d": r["outflow_7d_truncated"],
            }
            for r in sorted(rows, key=lambda x: x["outflow_1d_raw"], reverse=True)[:8]
        ],
    }
    write_json(args.output / "high_impact_pre_freeze_outflows_summary.json", summary)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
