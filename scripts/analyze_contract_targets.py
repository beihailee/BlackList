"""Classify all blacklisted Ethereum addresses into EOA vs. Smart Contract via eth_getCode.

Supports Topic 8 Question 3 (issuer contract blacklist vs. chain-level gate & DeFi/bridge bypass).
Reads the verified Ethereum core archive (events.csv, balances.csv, matches.csv), queries
historical bytecode length at the study cutoff block using JSON-RPC batching, and summarizes
EOA vs. contract freeze counts and D1/D2 balances by issuer.

Usage:
    python3 scripts/analyze_contract_targets.py
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import json
import os
from pathlib import Path
import time
import urllib.request

from recon.observation import ROOT, address, json_file, utc_now, write_csv, write_json

CORE_DIR = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20"
MATCH_DIR = ROOT / "data/recon/match_e7a32e2a4120dccb5d5cfe1edf360766"
OUT_DIR = ROOT / "data/observations/extensions"
CUTOFF_BLOCK = 26404630


def rpc_batch(urls: list[str], calls: list[dict], timeout: int = 30) -> list[dict]:
    payload = json.dumps(calls).encode("utf-8")
    for attempt in range(8):
        url = urls[attempt % len(urls)]
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "BlackList-Research/1.0"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list) and len(data) == len(calls):
                by_id = {item["id"]: item for item in data}
                if all(c["id"] in by_id and "result" in by_id[c["id"]] for c in calls):
                    return [by_id[c["id"]] for c in calls]
        except Exception:
            if attempt == 7:
                raise
        time.sleep(0.6 * (attempt + 1))
    raise RuntimeError("Batch RPC failed")


def fetch_code_map(urls: list[str], addrs: list[str], block_num: int, batch_size: int = 60, workers: int = 2) -> dict[str, int]:
    block_hex = hex(block_num)
    chunks = [addrs[i : i + batch_size] for i in range(0, len(addrs), batch_size)]

    def run_chunk(pair: tuple[int, list[str]]) -> dict[str, int]:
        idx_chunk, chunk = pair
        rotated = urls[idx_chunk % len(urls):] + urls[:idx_chunk % len(urls)]
        calls = [
            {"jsonrpc": "2.0", "id": idx, "method": "eth_getCode", "params": [addr, block_hex]}
            for idx, addr in enumerate(chunk)
        ]
        results = rpc_batch(rotated, calls)
        time.sleep(0.15)
        out = {}
        for addr, item in zip(chunk, results):
            code = (item.get("result") or "0x").removeprefix("0x")
            out[addr] = len(code) // 2
        return out

    code_bytes: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for partial in pool.map(run_chunk, enumerate(chunks)):
            code_bytes.update(partial)
    return code_bytes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rpc",
        default=os.getenv(
            "ETH_MONITOR_RPC_POOL",
            "https://rpc.mevblocker.io,https://ethereum-rpc.publicnode.com,https://mainnet.gateway.tenderly.co",
        ),
    )
    parser.add_argument("--batch-size", type=int, default=60)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    rpc_urls = [u.strip() for u in args.rpc.split(",") if u.strip()]

    with (CORE_DIR / "events.csv").open(encoding="utf-8", newline="") as f:
        events = list(csv.DictReader(f))
    with (CORE_DIR / "balances.csv").open(encoding="utf-8", newline="") as f:
        balances = list(csv.DictReader(f))
    with (MATCH_DIR / "matches.csv").open(encoding="utf-8", newline="") as f:
        matches = list(csv.DictReader(f))

    # Map event_id -> OFAC entity name if matched
    ofac_by_ev = {
        m["event_id"]: m["matched_entity_name"]
        for m in matches
        if m["match_layer"] == "ofac_sdn" and m["match_status"] == "matched"
    }
    ofac_by_addr: dict[str, str] = {}
    for e in events:
        if e["event_id"] in ofac_by_ev:
            ofac_by_addr[address(e["affected_address"])] = ofac_by_ev[e["event_id"]]

    # Collect D1 (freeze episode starts) and D2 (cutoff active) per (token, address)
    d1_map: dict[tuple[str, str], int] = {}
    for e in events:
        if e["event_class"] == "freezing" and e["blacklist_transition"].lower() == "true":
            key = (e["token_symbol"], address(e["affected_address"]))
            d1_map[key] = d1_map.get(key, 0) + int(e["balance_pre_event_raw"] or 0)

    d2_map: dict[tuple[str, str], int] = {}
    for b in balances:
        if b["balance_reference"] == "at_study_cutoff":
            key = (b["token_symbol"], address(b["address"]))
            d2_map[key] = int(b["balance_raw"] or 0)

    all_keys = sorted(set(d1_map.keys()) | set(d2_map.keys()))
    unique_addrs = sorted({addr for _, addr in all_keys})
    print(f"Scanning eth_getCode at block {CUTOFF_BLOCK:,} for {len(unique_addrs):,} unique blacklisted Ethereum addresses...")
    code_bytes = fetch_code_map(rpc_urls, unique_addrs, CUTOFF_BLOCK, batch_size=args.batch_size, workers=args.workers)

    rows = []
    for token, addr in all_keys:
        size = code_bytes[addr]
        kind = "smart_contract" if size > 0 else "eoa"
        rows.append({
            "token": token,
            "address": addr,
            "account_type": kind,
            "bytecode_bytes": size,
            "d1_balance_raw": d1_map.get((token, addr), 0),
            "d2_balance_raw": d2_map.get((token, addr), 0),
            "ofac_entity": ofac_by_addr.get(addr, ""),
        })

    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(
        args.output / "contract_targets.csv",
        ["token", "address", "account_type", "bytecode_bytes", "d1_balance_raw", "d2_balance_raw", "ofac_entity"],
        rows,
    )

    summary_by_token = {}
    for token in ("USDT", "USDC"):
        sub = [r for r in rows if r["token"] == token]
        contracts = [r for r in sub if r["account_type"] == "smart_contract"]
        eoas = [r for r in sub if r["account_type"] == "eoa"]
        tot_d1 = sum(r["d1_balance_raw"] for r in sub)
        tot_d2 = sum(r["d2_balance_raw"] for r in sub)
        c_d1 = sum(r["d1_balance_raw"] for r in contracts)
        c_d2 = sum(r["d2_balance_raw"] for r in contracts)
        top_contracts = sorted(contracts, key=lambda r: max(r["d1_balance_raw"], r["d2_balance_raw"]), reverse=True)[:10]
        summary_by_token[token] = {
            "total_addresses": len(sub),
            "eoa_count": len(eoas),
            "smart_contract_count": len(contracts),
            "smart_contract_share": round(len(contracts) / len(sub), 6) if sub else 0.0,
            "contract_ofac_count": sum(1 for r in contracts if r["ofac_entity"]),
            "contract_d1_total_token": str(Decimal(c_d1) / Decimal(10**6)),
            "contract_d1_share": round(c_d1 / tot_d1, 6) if tot_d1 else 0.0,
            "contract_d2_total_token": str(Decimal(c_d2) / Decimal(10**6)),
            "contract_d2_share": round(c_d2 / tot_d2, 6) if tot_d2 else 0.0,
            "top_contracts": [
                {
                    "address": r["address"],
                    "bytecode_bytes": r["bytecode_bytes"],
                    "d1_token": str(Decimal(r["d1_balance_raw"]) / Decimal(10**6)),
                    "d2_token": str(Decimal(r["d2_balance_raw"]) / Decimal(10**6)),
                    "ofac_entity": r["ofac_entity"],
                }
                for r in top_contracts
            ],
        }

    overall_contracts = len({r["address"] for r in rows if r["account_type"] == "smart_contract"})
    summary = {
        "generated_at_utc": utc_now(),
        "rpc_host": ",".join(urllib.request.urlsplit(u).netloc for u in rpc_urls),
        "cutoff_block": CUTOFF_BLOCK,
        "unique_addresses_scanned": len(unique_addrs),
        "unique_smart_contracts": overall_contracts,
        "unique_eoa": len(unique_addrs) - overall_contracts,
        "unique_smart_contract_share": round(overall_contracts / len(unique_addrs), 6) if unique_addrs else 0.0,
        "by_token": summary_by_token,
    }
    write_json(args.output / "contract_targets_summary.json", summary)
    print(json.dumps({
        "unique_addresses_scanned": summary["unique_addresses_scanned"],
        "unique_smart_contracts": summary["unique_smart_contracts"],
        "unique_smart_contract_share": summary["unique_smart_contract_share"],
        "by_token": {
            t: {k: v for k, v in d.items() if k != "top_contracts"}
            for t, d in summary_by_token.items()
        },
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
