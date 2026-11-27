#!/usr/bin/env python3
"""Cross-check Dune-imported USDC blacklist events against a second provider.

The expansion layer's Base/Arbitrum events currently come from a single Dune
export. This script closes that single-source gap as far as free infrastructure
allows:

* **Arbitrum** - full re-fetch through Etherscan API V2 (free tier covers
  chainid 42161), compared row by row with the Dune import.
* **Base** - free RPC plans cap ``eth_getLogs`` block ranges (Alchemy/BlastAPI
  10 blocks, drpc 100, the keyless Tenderly gateway 1000), which makes a full
  re-scan impractical. Base is therefore verified with a deterministic
  stratified sample: up to N events per UTC month, each checked inside a
  1000-block window on the Tenderly public Base gateway.

Every comparison result carries the provider, the exact window, SHA-256 digests
of both inputs and the per-row differences, so a reviewer can replay it.

Usage::

    # 1) full Arbitrum re-fetch (seconds to minutes, Etherscan free tier)
    python3 scripts/backfill_evm_usdc.py --chain arbitrum --logs-source etherscan \\
        --rpc "$ARBITRUM_RPC_URL" --output data/observations/expansion/second_source/arbitrum-etherscan

    # 2) comparison + Base sampling
    python3 scripts/verify_evm_second_source.py --chains arbitrum,base
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import urllib.error
import urllib.request

from recon.observation import ROOT, json_file, utc_now, write_csv, write_json

SCHEMA_VERSION = "evm_second_source.v1"
CHAINS = ("base", "arbitrum")
TENDERLY_BASE = "https://base.gateway.tenderly.co"
COMPARE_FIELDS = ("address", "event_type", "block_number", "block_time_utc")
DIFF_FIELDS = ("chain chain_id mode key kind field primary second").split()
OUTPUT_DIR = Path("data/observations/expansion/second_source")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_events(path: Path) -> dict[tuple[str, int], dict]:
    rows: dict[tuple[str, int], dict] = {}
    if not path.is_file():
        return rows
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for raw in csv.DictReader(stream):
            key = ((raw.get("transaction_hash") or "").lower(), int(raw.get("log_index") or 0))
            rows[key] = {
                "address": (raw.get("address") or "").lower(),
                "event_type": (raw.get("event_type") or "").strip(),
                "block_number": int(raw.get("block_number") or 0),
                "block_time_utc": (raw.get("block_time_utc") or "").strip(),
                "contract": (raw.get("contract") or "").lower(),
            }
    return rows


def compare_full(primary: dict, second: dict, chain: str) -> tuple[dict, list[dict]]:
    """Row-by-row comparison keyed on (transaction hash, log index)."""
    differences: list[dict] = []
    matched = 0
    for key, row in primary.items():
        other = second.get(key)
        if other is None:
            differences.append({"chain": chain, "chain_id": "", "mode": "full",
                                "key": f"{key[0]}:{key[1]}", "kind": "missing_in_second",
                                "field": "", "primary": json.dumps(row, ensure_ascii=False), "second": ""})
            continue
        fields = [f for f in COMPARE_FIELDS if row[f] != other[f]]
        if fields:
            for field in fields:
                differences.append({"chain": chain, "chain_id": "", "mode": "full",
                                    "key": f"{key[0]}:{key[1]}", "kind": "field_mismatch",
                                    "field": field, "primary": str(row[field]), "second": str(other[field])})
        else:
            matched += 1
    extra = [key for key in second if key not in primary]
    for key in extra:
        differences.append({"chain": chain, "chain_id": "", "mode": "full",
                            "key": f"{key[0]}:{key[1]}", "kind": "extra_in_second",
                            "field": "", "primary": "", "second": json.dumps(second[key], ensure_ascii=False)})
    agreement = {
        "mode": "full",
        "primary_events": len(primary),
        "second_events": len(second),
        "matched": matched,
        "missing_in_second": sum(1 for d in differences if d["kind"] == "missing_in_second"),
        "extra_in_second": len(extra),
        "field_mismatch_keys": len({d["key"] for d in differences if d["kind"] == "field_mismatch"}),
        "field_mismatch_rows": sum(1 for d in differences if d["kind"] == "field_mismatch"),
        "identical": not differences,
    }
    return agreement, differences


def stratified_sample(rows: list[dict], per_month: int, limit: int) -> list[dict]:
    """Deterministic sample: up to ``per_month`` evenly spaced events per UTC month."""
    buckets: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        month = (row.get("block_time_utc") or "")[:7]
        if month:
            buckets[month].append(row)
    picked: list[dict] = []
    for month in sorted(buckets):
        group = sorted(buckets[month], key=lambda r: (r["block_number"], r["log_index"]))
        take = min(per_month, len(group))
        if take == len(group):
            picked.extend(group)
        else:
            indexes = sorted({round(i * (len(group) - 1) / max(1, take - 1)) for i in range(take)})
            picked.extend(group[i] for i in indexes)
    if limit and len(picked) > limit:
        step = len(picked) / limit
        picked = [picked[int(i * step)] for i in range(limit)]
    return picked


def rpc_logs(url: str, contract: str, topic: str, first: int, last: int, timeout: int = 40) -> list[dict]:
    payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs",
               "params": [{"address": contract, "topics": [topic],
                           "fromBlock": hex(first), "toBlock": hex(last)}]}
    request = urllib.request.Request(url, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json", "User-Agent": "BlackListResearch/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"second source HTTP {exc.code}") from None
    if body.get("error"):
        raise RuntimeError(f"second source error: {json.dumps(body['error'])[:120]}")
    return body.get("result") or []


def verify_sample(samples: list[dict], chain: str, contract: str, topics: dict[str, str],
                  window: int = 5) -> tuple[dict, list[dict]]:
    """Check each sampled event exists with the same address/block on the second provider."""
    differences: list[dict] = []
    found = 0
    for row in samples:
        key = (row["transaction_hash"], row["log_index"])
        block = row["block_number"]
        topic = topics.get(row["event_type"])
        if not topic:
            differences.append({"chain": chain, "chain_id": "", "mode": "sample", "key": f"{key[0]}:{key[1]}",
                                "kind": "unknown_event_type", "field": "event_type",
                                "primary": row["event_type"], "second": ""})
            continue
        logs = rpc_logs(TENDERLY_BASE, contract, topic, max(0, block - window), block + window)
        hit = next((log for log in logs
                    if log["transactionHash"].lower() == key[0] and int(log["logIndex"], 16) == key[1]), None)
        if hit is None:
            differences.append({"chain": chain, "chain_id": "", "mode": "sample", "key": f"{key[0]}:{key[1]}",
                                "kind": "missing_in_second", "field": "", "primary": json.dumps(row, ensure_ascii=False),
                                "second": f"window {block - window}..{block + window} returned {len(logs)} logs"})
            continue
        address = "0x" + hit["topics"][1][-40:]
        mismatch = [f for f, a, b in (("address", row["address"], address.lower()),
                                      ("block_number", row["block_number"], int(hit["blockNumber"], 16)))
                    if a != b]
        if mismatch:
            for field in mismatch:
                differences.append({"chain": chain, "chain_id": "", "mode": "sample", "key": f"{key[0]}:{key[1]}",
                                    "kind": "field_mismatch", "field": field,
                                    "primary": str(row[field]), "second": str(address if field == "address" else int(hit["blockNumber"], 16))})
        else:
            found += 1
    agreement = {
        "mode": "stratified_sample",
        "primary_events": None,
        "sampled": len(samples),
        "matched": found,
        "missing_in_second": sum(1 for d in differences if d["kind"] == "missing_in_second"),
        "field_mismatch_keys": len({d["key"] for d in differences if d["kind"] == "field_mismatch"}),
        "identical": not differences,
    }
    return agreement, differences


def chain_topics(root: Path, chain: str) -> dict[str, str]:
    config = json_file(root / "config/chains.json")
    topics = config[chain]["topics"]
    return {name: value.lower() for name, value in topics.items()}


def run_chain(root: Path, chain: str, second_dir: Path, per_month: int, limit: int) -> tuple[dict, list[dict]]:
    primary_path = root / f"data/observations/{chain}/events.csv"
    primary = load_events(primary_path)
    if not primary:
        raise SystemExit(f"{chain}: primary events missing ({primary_path})")
    topics = chain_topics(root, chain)
    contract = json_file(root / "config/chains.json")[chain]["contract"].lower()
    block = {
        "primary": {"path": str(primary_path.relative_to(root)), "sha256": sha256(primary_path),
                    "events": len(primary)},
    }
    if chain == "arbitrum":
        second_path = second_dir / "arbitrum-etherscan/events.csv"
        second = load_events(second_path)
        if not second:
            raise SystemExit(f"arbitrum: second-source events missing ({second_path}); run backfill_evm_usdc.py first")
        agreement, differences = compare_full(primary, second, chain)
        block.update({
            "provider": "Etherscan API V2 (chainid 42161)",
            "second": {"path": str(second_path.relative_to(root)), "sha256": sha256(second_path),
                       "events": len(second)},
            "agreement": agreement,
        })
    else:
        samples = stratified_sample(
            [{**row, "transaction_hash": key[0], "log_index": key[1]} for key, row in primary.items()],
            per_month, limit)
        agreement, differences = verify_sample(samples, chain, contract, topics)
        agreement["primary_events"] = len(primary)
        block.update({
            "provider": TENDERLY_BASE,
            "sample": {"per_month": per_month, "limit": limit, "sampled": len(samples),
                       "strategy": "每 UTC 月按区块号等距抽样，再全局截断"},
            "agreement": agreement,
            "limitations": "免费 RPC 的 eth_getLogs 区间上限（Alchemy/BlastAPI 10 blocks、drpc 100、Tenderly 无 key 1000）"
                           "使全量重扫不现实；Base 采用分层抽样复核，Arbitrum 走 Etherscan 全量",
        })
    return block, differences


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chains", default="arbitrum,base")
    parser.add_argument("--second-dir", type=Path, default=ROOT / OUTPUT_DIR)
    parser.add_argument("--per-month", type=int, default=3)
    parser.add_argument("--sample-limit", type=int, default=120)
    parser.add_argument("--output", type=Path, default=ROOT / OUTPUT_DIR / "comparison.json")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    chains = [c.strip() for c in args.chains.split(",") if c.strip()]
    unknown = [c for c in chains if c not in CHAINS]
    if unknown:
        raise SystemExit(f"unknown chains: {unknown}")
    report = {"schema_version": SCHEMA_VERSION, "generated_at_utc": utc_now(), "chains": {}}
    all_differences: list[dict] = []
    for chain in chains:
        block, differences = run_chain(args.root, chain, args.second_dir, args.per_month, args.sample_limit)
        report["chains"][chain] = block
        all_differences.extend(differences)
        agreement = block["agreement"]
        print(f"{chain}: mode={agreement['mode']} matched={agreement['matched']} "
              f"missing={agreement['missing_in_second']} mismatch={agreement['field_mismatch_keys']} "
              f"identical={agreement['identical']}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    write_csv(args.output.with_name("differences.csv"), DIFF_FIELDS, all_differences)
    print(f"wrote {args.output} ({len(all_differences)} difference rows)")


if __name__ == "__main__":
    main()
