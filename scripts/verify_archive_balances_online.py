"""Spot-check Ethereum archival D1/D2 balances live against two independent public RPCs.

Zero third-party dependencies and no API keys required. Reads pinned rows from
``data/recon/core_.../balances.csv`` and queries ``balanceOf`` plus blacklist state
directly at each row's historical ``balance_block_number`` on Ethereum mainnet.

Examples:
    python3 scripts/verify_archive_balances_online.py
    python3 scripts/verify_archive_balances_online.py --samples 20 --seed 42
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import os
from pathlib import Path
import random
import sys

from recon.observation import Http, ROOT, address, json_file

BALANCES_PATH = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20/balances.csv"
BALANCE_OF = "0x70a08231"
BLACKLIST_SELECTORS = {
    "USDT": "0x59bf1abe",  # getBlackListStatus(address)
    "USDC": "0xfe575a87",  # isBlacklisted(address)
}


def encode_addr_call(selector: str, wallet: str) -> str:
    return selector + "0" * 24 + address(wallet)[2:]


def decode_uint(hex_value: str) -> int:
    clean = hex_value.removeprefix("0x")
    if not clean:
        raise ValueError("Empty eth_call response")
    return int(clean, 16)


def select_stratified(rows: list[dict], samples: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    strata = [
        ("USDT", "at_freeze"),
        ("USDC", "at_freeze"),
        ("USDT", "at_study_cutoff"),
        ("USDC", "at_study_cutoff"),
    ]
    per_stratum = max(1, samples // len(strata))
    chosen: list[dict] = []
    used_ids: set[str] = set()
    for token, ref in strata:
        pool = [r for r in rows if r["token_symbol"] == token and r["balance_reference"] == ref and r["balance_raw"]]
        pos = [r for r in pool if int(r["balance_raw"]) > 0]
        zero = [r for r in pool if int(r["balance_raw"]) == 0]
        picked: list[dict] = []
        if pos:
            picked.extend(rng.sample(pos, min(max(1, per_stratum - 1), len(pos))))
        remaining = per_stratum - len(picked)
        if remaining > 0 and zero:
            picked.extend(rng.sample(zero, min(remaining, len(zero))))
        remaining = per_stratum - len(picked)
        if remaining > 0:
            rest = [r for r in pool if r["query_id"] not in {p["query_id"] for p in picked}]
            picked.extend(rng.sample(rest, min(remaining, len(rest))))
        for item in picked:
            if item["query_id"] not in used_ids:
                used_ids.add(item["query_id"])
                chosen.append(item)
    return chosen[:samples]


def verify_row(row: dict, rpcs: list[Http]) -> dict:
    contract = address(row["token_contract"])
    wallet = address(row["address"])
    block_hex = hex(int(row["balance_block_number"]))
    bal_data = encode_addr_call(BALANCE_OF, wallet)
    bl_data = encode_addr_call(BLACKLIST_SELECTORS[row["token_symbol"]], wallet)

    expected_bal = int(row["balance_raw"])
    expected_bl = row["blacklist_state_at_balance_block"] == "blacklisted"

    provider_results = []
    for rpc in rpcs:
        got_bal = decode_uint(rpc.rpc("eth_call", [{"to": contract, "data": bal_data}, block_hex]))
        got_bl = decode_uint(rpc.rpc("eth_call", [{"to": contract, "data": bl_data}, block_hex])) != 0
        provider_results.append((rpc.host, got_bal, got_bl))

    bal_ok = all(b == expected_bal for _, b, _ in provider_results)
    bl_ok = all(bl == expected_bl for _, _, bl in provider_results)
    return {
        "token": row["token_symbol"],
        "ref": row["balance_reference"],
        "block": int(row["balance_block_number"]),
        "address": wallet,
        "expected_bal": expected_bal,
        "expected_bl": expected_bl,
        "providers": provider_results,
        "passed": bal_ok and bl_ok,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--balances", type=Path, default=BALANCES_PATH)
    parser.add_argument("--samples", type=int, default=12, help="Number of stratified rows to verify live")
    parser.add_argument("--seed", type=int, default=2026, help="Deterministic random seed")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent RPC verification threads")
    args = parser.parse_args()

    if not args.balances.is_file():
        print(f"FAIL  Archive balances file not found: {args.balances}", file=sys.stderr)
        return 1

    primary_url = os.getenv("ETH_MONITOR_RPC", "https://mainnet.gateway.tenderly.co")
    ref_url = os.getenv("ETH_MONITOR_REFERENCE_RPC", "https://rpc.mevblocker.io")
    rpcs = [Http(primary_url), Http(ref_url)]
    if len({r.host for r in rpcs}) < 2:
        print("FAIL  Provide two distinct Ethereum archive RPC hosts", file=sys.stderr)
        return 1

    with args.balances.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    selected = select_stratified(rows, args.samples, args.seed)
    print(f"Verifying {len(selected)} stratified Ethereum archive rows against {rpcs[0].host} & {rpcs[1].host}...")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda r: verify_row(r, rpcs), selected))

    passed = 0
    for res in results:
        status = "MATCH" if res["passed"] else "MISMATCH"
        if res["passed"]:
            passed += 1
        token_amt = Decimal(res["expected_bal"]) / Decimal(10**6)
        short_addr = f"{res['address'][:8]}..{res['address'][-4:]}"
        print(f"  [{status}] {res['token']:4s} {res['ref']:15s} blk={res['block']:8d} {short_addr}  bal={token_amt:>16,.6f}  bl={res['expected_bl']}")
        if not res["passed"]:
            for host, b, bl in res["providers"]:
                print(f"           -> {host}: bal={Decimal(b)/Decimal(10**6):,.6f}, bl={bl}")

    if passed != len(results):
        print(f"FAIL  Online archive balance check: {passed}/{len(results)} matched", file=sys.stderr)
        return 1
    print(f"PASS  Online archive balance check: {passed}/{len(results)} rows matched across 2 independent Ethereum RPCs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
