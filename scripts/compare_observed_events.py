"""Retrieve the pinned Ethereum log slice and compare USDT events with Tron."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import os
from pathlib import Path

from backfill_tron_usdt import millis
from monitor_ethereum import fetch_logs
from recon.observation import Http, ROOT, address, json_file, write_csv, write_json

START = "2020-06-16T04:39:08Z"
END = "2026-11-13T07:44:48Z"


def collect_ethereum(output):
    cfg = json_file(ROOT / "config/contracts.json")
    scope = json_file(ROOT / "config/study_scope.json")
    contracts = {address(x["contract"]): (token, {e["topic0"]: name for name, e in x["events"].items()})
                 for token, x in cfg["tokens"].items()}
    lo, hi = scope["observation_start_block"], scope["study_cutoff_block"]
    primary = Http(os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co"))
    if int(primary.rpc("eth_chainId", []), 16) != 1:
        raise ValueError("Ethereum mainnet required")
    for block, timestamp in [(lo, START), (hi, "2026-11-13T07:44:47Z")]:
        header = primary.rpc("eth_getBlockByNumber", [hex(block), False])
        if int(header["timestamp"], 16) * 1000 != millis(timestamp):
            raise ValueError("Provider block timestamp disagrees with pinned study window")
    logs = fetch_logs(primary, lo, hi, contracts)
    totals = dict(Counter(row["token"] for row in logs.values()))
    expected = json_file(ROOT / "dataset_manifest.json")["scope"]["events"]
    if len(logs) != expected:
        raise ValueError(f"Provider returned {len(logs)} events, pinned manifest expects {expected}")
    path = output / "ethereum-logs.json"
    write_json(path, sorted(logs.values(), key=lambda row: (row["block_number"], row["log_index"])))
    write_json(output / "ethereum-source.json", {
        "provider_host": primary.host, "block_from": lo, "block_through": hi,
        "utc_start_inclusive": START, "utc_end_exclusive": END, "event_counts": totals,
        "count_matches_pinned_manifest": True, "logs_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    })


def collect_tron_boundaries(output):
    key = os.getenv("TRONGRID_API_KEY")
    api = Http(os.getenv("TRON_API_URL") or "https://api.trongrid.io",
               {"TRON-PRO-API-KEY": key} if key else None)
    head = api.request("/walletsolidity/getnowblock")["block_header"]["raw_data"]

    def header(height):
        block = api.request("/wallet/getblock", {"id_or_num": str(height), "detail": False})
        meta = block["block_header"]["raw_data"]
        if int(meta["number"]) != height:
            raise ValueError("Tron returned the wrong block header")
        return {"number": height, "hash": block["blockID"], "timestamp_ms": int(meta["timestamp"])}

    def first_at_or_after(target, low, high):
        while low < high:
            mid = (low + high) // 2
            if header(mid)["timestamp_ms"] < target:
                low = mid + 1
            else:
                high = mid
        return low

    if millis(END) > int(head["timestamp"]):
        raise ValueError("The study window extends past the solidified Tron head")
    # At most one block can be produced per 3-second slot. Use it as a
    # starting bracket only, and verify both sides against block headers.
    def bracket(target):
        nearest = int(head["number"]) - (int(head["timestamp"]) - target) // 3000
        low = max(1, nearest - 1)
        return (low if header(low)["timestamp_ms"] < target else 1, int(head["number"]))

    first = first_at_or_after(millis(START), *bracket(millis(START)))
    after = first_at_or_after(millis(END), *bracket(millis(END)))
    boundaries = {"first_block": header(first), "start_predecessor": header(first - 1),
                  "last_block": header(after - 1), "end_successor": header(after)}
    if not (boundaries["start_predecessor"]["timestamp_ms"] < millis(START)
            <= boundaries["first_block"]["timestamp_ms"]
            and boundaries["last_block"]["timestamp_ms"] < millis(END)
            <= boundaries["end_successor"]["timestamp_ms"]):
        raise ValueError("Tron boundary headers do not bracket the study timestamps")
    write_json(output / "tron-boundaries.json", {**boundaries, "provider_host": api.host})



def compare(ethereum, tron, output):
    provenance = json_file(ethereum / "ethereum-source.json")
    logs_path = ethereum / "ethereum-logs.json"
    if hashlib.sha256(logs_path.read_bytes()).hexdigest() != provenance["logs_sha256"]:
        raise ValueError("Historical Ethereum log file does not match provenance")
    logs = json_file(logs_path)
    summary = json_file(tron / "summary.json")
    if (not summary["complete_requested_window"]
            or summary["start_ms"] != millis(START)
            or summary["covered_end_exclusive_ms"] != millis(END)):
        raise ValueError("Tron backfill must cover the full common observation window")
    if summary["receipt_checks"].get("mismatch"):
        raise ValueError("Resolve Tron receipt mismatches before comparing")
    tron_path = tron / "events.csv"
    with tron_path.open(encoding="utf-8", newline="") as f:
        tron_rows = list(csv.DictReader(f))
    if len(tron_rows) != summary["event_count"]:
        raise ValueError("Tron event table count disagrees with its collection summary")
    boundary_path = tron / "tron-boundaries.json"
    boundaries = json_file(boundary_path) if boundary_path.is_file() else None
    if boundaries and any(not boundaries["first_block"]["number"] <= int(row["block_number"])
                              <= boundaries["last_block"]["number"] for row in tron_rows):
        raise ValueError("Tron event falls outside the verified block boundaries")
    data = []
    for chain, rows in [("ethereum", logs), ("tron", tron_rows)]:
        subset = [r for r in rows if r["token"] == "USDT"]
        counts = Counter(r["event_type"] for r in subset)
        data.append({"chain": chain, "token": "USDT", "freezing_logs": counts["freezing"],
                     "unfreezing_logs": counts["unfreezing"],
                     "destruction_logs": counts["destruction"] if chain == "ethereum" else "",
                     "freezing_unique_addresses": len({r["address"] for r in subset if r["event_type"] == "freezing"}),
                     "destruction_status": "collected" if chain == "ethereum" else "not_in_collection_scope"})
    write_csv(output / "usdt_chain_comparison.csv", list(data[0]), data)
    write_json(output / "usdt_chain_comparison.json", {
        "utc_start_inclusive": START, "utc_end_exclusive": END,
        "unit": "contract logs and distinct per-chain addresses; no cross-chain entity attribution",
        "ethereum_source": provenance, "tron_source": summary, "tron_boundaries": boundaries,
        "tron_events_sha256": hashlib.sha256(tron_path.read_bytes()).hexdigest(), "counts": data,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ethereum", type=Path, default=ROOT / "data/observations/ethereum-study")
    parser.add_argument("--tron", type=Path, default=ROOT / "data/observations/tron")
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/comparison")
    parser.add_argument("--fetch-ethereum", action="store_true")
    parser.add_argument("--fetch-tron-bounds", action="store_true")
    parser.add_argument("--inputs-only", action="store_true")
    args = parser.parse_args()
    if args.fetch_ethereum:
        collect_ethereum(args.ethereum)
    if args.fetch_tron_bounds:
        collect_tron_boundaries(args.tron)
    if not args.inputs_only:
        compare(args.ethereum, args.tron, args.output)


if __name__ == "__main__":
    main()
