"""Compact immutable historical snapshots and live SQLite increments into a rolling archive.

Features:
- Keeps pinned historical snapshots untouched so offline paper verification always passes.
- Deduplicates by normalized (chain, transaction_hash, log_index) and standardizes tx_hash
  formats (0x-prefixed 66-char hex for Ethereum; 64-char hex without 0x for TRON).
- Carries forward live-captured balances (observed_balance_raw) for newly frozen addresses.
- Runs ex-post watchlist screening against disclosed exchange wallets (Binance 2022) and
  known OFAC-matched addresses, with optional webhook delivery.
- Writes rolling_checkpoint.json so future live runs can resume from the compacted frontier
  instead of rescanning from 2026-11-13.

Usage:
    python3 scripts/merge_live_archive.py --write
    python3 scripts/merge_live_archive.py --write --webhook-url https://example.com/hook
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.request

from backfill_tron_usdt import tron_address
from build_study import OBSERVATIONS, WALLETS, read_csv
from recon.observation import ROOT, address, json_file, utc_now, write_csv, write_json

ARCHIVE_DIR = OBSERVATIONS / "archive"
MATCH_PATH = ROOT / "data/recon/match_e7a32e2a4120dccb5d5cfe1edf360766/matches.csv"
CORE_EVENTS_PATH = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20/events.csv"
MERGED_FIELDS = [
    "chain", "token", "event_type", "block_number", "block_time_utc",
    "transaction_hash", "log_index", "address", "contract",
    "source_layer", "observed_balance_raw", "first_observed_at",
    "watchlist_hit", "watchlist_label",
]


def norm_tx(chain: str, tx: str) -> str:
    clean = tx.strip().lower().removeprefix("0x")
    return ("0x" + clean) if chain == "ethereum" else clean


def norm_addr(chain: str, addr: str) -> str:
    return tron_address(addr) if chain == "tron" else address(addr)


def load_watchlist() -> dict[tuple[str, str], dict]:
    wl: dict[tuple[str, str], dict] = {}
    if WALLETS.is_file():
        for row in read_csv(WALLETS):
            chain = row["chain"]
            key = (chain, norm_addr(chain, row["address"]))
            wl[key] = {
                "category": "disclosed_exchange_wallet",
                "label": f"{row['exchange']} (disclosed {row['label_date']})",
                "label_date": row["label_date"],
                "source": row["source_url"],
            }
    if MATCH_PATH.is_file() and CORE_EVENTS_PATH.is_file():
        ev_addr = {
            r["event_id"]: address(r["affected_address"])
            for r in read_csv(CORE_EVENTS_PATH)
        }
        for m in read_csv(MATCH_PATH):
            if m["match_layer"] == "ofac_sdn" and m["match_status"] == "matched":
                addr = ev_addr.get(m["event_id"])
                if addr and ("ethereum", addr) not in wl:
                    wl[("ethereum", addr)] = {
                        "category": "ofac_sdn_known_address",
                        "label": f"OFAC SDN: {m['matched_entity_name']}",
                        "label_date": m.get("sanctions_public_timestamp", ""),
                        "source": m.get("match_source_name", "OFAC SDN"),
                    }
    return wl


def load_eth_time_map() -> dict[tuple[str, int], str]:
    tmap: dict[tuple[str, int], str] = {}
    if CORE_EVENTS_PATH.is_file():
        for r in read_csv(CORE_EVENTS_PATH):
            tmap[(norm_tx("ethereum", r["tx_hash"]), int(r["log_index"]))] = r["block_time_utc"]
    return tmap


def build_merged(archive_dir: Path = ARCHIVE_DIR, write: bool = False, webhook_url: str | None = None) -> dict:
    watchlist = load_watchlist()
    eth_times = load_eth_time_map()
    by_key: dict[tuple[str, str, int], dict] = {}

    def ingest(row: dict, layer: str):
        chain = row["chain"]
        tx = norm_tx(chain, row["transaction_hash"])
        log_idx = int(row["log_index"])
        addr = norm_addr(chain, row["address"])
        key = (chain, tx, log_idx)
        # Keep historical snapshot priority if duplicate, but enrich observed_balance_raw if present
        if key in by_key:
            if not by_key[key]["observed_balance_raw"] and row.get("observed_balance_raw"):
                by_key[key]["observed_balance_raw"] = str(row["observed_balance_raw"])
            return

        ts_utc = row.get("block_time_utc") or ""
        if not ts_utc and row.get("block_timestamp"):
            ts_utc = datetime.fromtimestamp(int(row["block_timestamp"]), timezone.utc).isoformat()
        elif not ts_utc and row.get("timestamp_ms"):
            ts_utc = datetime.fromtimestamp(int(row["timestamp_ms"]) / 1000, timezone.utc).isoformat()
        elif not ts_utc and chain == "ethereum":
            ts_utc = eth_times.get((tx, log_idx), "")

        hit = watchlist.get((chain, addr))
        by_key[key] = {
            "chain": chain,
            "token": row["token"],
            "event_type": row["event_type"],
            "block_number": int(row["block_number"]),
            "block_time_utc": ts_utc,
            "transaction_hash": tx,
            "log_index": log_idx,
            "address": addr,
            "contract": row["contract"],
            "source_layer": layer,
            "observed_balance_raw": str(row.get("observed_balance_raw") or ""),
            "first_observed_at": row.get("first_observed_at") or "",
            "watchlist_hit": hit["category"] if hit else "",
            "watchlist_label": hit["label"] if hit else "",
        }

    # 1. Immutable historical snapshots
    eth_hist = OBSERVATIONS / "ethereum-study" / "ethereum-logs.json"
    if eth_hist.is_file():
        for row in json_file(eth_hist):
            ingest(row, "historical_snapshot")

    tron_hist = OBSERVATIONS / "tron" / "events.csv"
    if tron_hist.is_file():
        for row in read_csv(tron_hist):
            ingest(row, "historical_snapshot")

    # 2. Previously compacted rolling archive (if any)
    existing_merged = archive_dir / "merged_events.csv"
    if existing_merged.is_file():
        for row in read_csv(existing_merged):
            ingest(row, row.get("source_layer") or "rolling_compacted")

    # 3. Live incremental captures
    eth_live = OBSERVATIONS / "ethereum" / "events.csv"
    if eth_live.is_file():
        for row in read_csv(eth_live):
            ingest(row, "live_incremental")

    tron_live = OBSERVATIONS / "tron-live" / "events.csv"
    if tron_live.is_file():
        for row in read_csv(tron_live):
            ingest(row, "live_incremental")

    merged = sorted(
        by_key.values(),
        key=lambda r: (r["block_time_utc"] or "", r["chain"], r["block_number"], r["log_index"]),
    )

    layer_counts = Counter(r["source_layer"] for r in merged)
    chain_counts = Counter(r["chain"] for r in merged)
    live_rows = [r for r in merged if r["source_layer"] != "historical_snapshot"]
    live_balances_captured = sum(1 for r in live_rows if r["observed_balance_raw"])
    live_alerts = [r for r in live_rows if r["watchlist_hit"]]
    all_exchange_hits = [r for r in merged if r["watchlist_hit"] == "disclosed_exchange_wallet"]

    # Determine rolling frontier blocks / timestamps from live summaries or merged rows
    eth_summary_path = OBSERVATIONS / "ethereum" / "summary.json"
    tron_summary_path = OBSERVATIONS / "tron-live" / "summary.json"
    eth_frontier_block = max((r["block_number"] for r in merged if r["chain"] == "ethereum"), default=26404630)
    if eth_summary_path.is_file():
        s = json_file(eth_summary_path)
        if s.get("verified_through_block"):
            eth_frontier_block = max(eth_frontier_block, int(s["verified_through_block"]))

    tron_frontier_ms = 1794555888000  # 2026-11-13T07:44:48Z
    if tron_summary_path.is_file():
        s = json_file(tron_summary_path)
        if s.get("covered_end_exclusive_ms"):
            tron_frontier_ms = max(tron_frontier_ms, int(s["covered_end_exclusive_ms"]))

    checkpoint = {
        "generated_at_utc": utc_now(),
        "total_events": len(merged),
        "by_layer": dict(layer_counts),
        "by_chain": dict(chain_counts),
        "live_events_merged": len(live_rows),
        "live_balances_captured": live_balances_captured,
        "ethereum_frontier_block": eth_frontier_block,
        "ethereum_next_block": eth_frontier_block + 1,
        "tron_frontier_exclusive_ms": tron_frontier_ms,
        "tron_next_start_utc": datetime.fromtimestamp(tron_frontier_ms / 1000, timezone.utc).isoformat(),
        "watchlist_catalog_size": len(watchlist),
        "live_watchlist_alerts": live_alerts[:50],
        "historical_exchange_hits": len(all_exchange_hits),
        "merged_csv_sha256": None,
    }

    if write:
        archive_dir.mkdir(parents=True, exist_ok=True)
        out_csv = archive_dir / "merged_events.csv"
        write_csv(out_csv, MERGED_FIELDS, merged)
        checkpoint["merged_csv_sha256"] = hashlib.sha256(out_csv.read_bytes()).hexdigest()
        write_json(archive_dir / "rolling_checkpoint.json", checkpoint)

    if webhook_url and live_alerts:
        payload = json.dumps({
            "source": "BlackList-Observatory",
            "alert_mode": "ex_post_confirmed_watchlist_match",
            "generated_at_utc": checkpoint["generated_at_utc"],
            "alert_count": len(live_alerts),
            "alerts": live_alerts[:20],
        }).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "BlackList-Observatory/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10):
            pass

    return {"checkpoint": checkpoint, "rows": merged}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write merged_events.csv and rolling_checkpoint.json")
    parser.add_argument("--output", type=Path, default=ARCHIVE_DIR)
    parser.add_argument("--webhook-url", default=None, help="Optional webhook URL for ex-post live watchlist alerts")
    args = parser.parse_args()
    result = build_merged(archive_dir=args.output, write=args.write, webhook_url=args.webhook_url)
    print(json.dumps(result["checkpoint"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
