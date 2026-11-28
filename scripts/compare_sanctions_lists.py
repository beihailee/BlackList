#!/usr/bin/env python3
"""Match our observed addresses against multi-list sanctions wallets.

C3's remaining gap was "only OFAC". `scripts/fetch_sanctions_wallets.py` pins an
OpenSanctions snapshot that aggregates the US, EU, UN, UK and other programmes,
and this script answers three questions at the address level:

* how many of our per-chain addresses appear in **any** aggregated list;
* how many appear in **US OFAC** specifically (the delivered baseline);
* how many appear **only** on non-OFAC lists - the part the old analysis missed.

TRON addresses are stored as 20-byte hex in our event tables, so they are
re-encoded to Base58Check before matching.

Usage::

    python3 scripts/compare_sanctions_lists.py
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from recon.observation import ROOT, json_file, write_csv, write_json
from recon.provenance import max_time_in_csv, min_time, stamps

SCHEMA_VERSION = "sanctions_multi_list.v1"
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
OFAC_PREFIX = "us_ofac"
MATCH_FIELDS = ("chain address display_address caption lists entity_id").split()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tron_hex_to_base58(value: str) -> str:
    raw = bytes.fromhex("41" + value.lower().removeprefix("0x"))
    checksum = hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    payload = raw + checksum
    number = int.from_bytes(payload, "big")
    encoded = ""
    while number:
        number, remainder = divmod(number, 58)
        encoded = ALPHABET[remainder] + encoded
    return "1" * (len(payload) - len(payload.lstrip(b"\x00"))) + encoded


def load_sanctioned(path: Path) -> tuple[dict[str, dict], dict[str, int]]:
    wallets: dict[str, dict] = {}
    by_dataset: dict[str, int] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            address = (row.get("address") or "").strip()
            kind = (row.get("address_type") or "").strip()
            if not address:
                continue
            key = address if kind == "tron" else address.lower()
            datasets = [item for item in (row.get("datasets") or "").split(";") if item]
            entry = wallets.setdefault(key, {"lists": set(), "caption": row.get("caption") or "",
                                             "entity_id": row.get("entity_id") or ""})
            entry["lists"].update(datasets)
            for dataset in datasets:
                by_dataset[dataset] = by_dataset.get(dataset, 0) + 1
    return wallets, by_dataset


def our_addresses(root: Path) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    logs = root / "data/observations/ethereum-study/ethereum-logs.json"
    if logs.is_file():
        out["ethereum"] = {str(row["address"]).lower() for row in json_file(logs) if row.get("address")}
    for chain in ("base", "arbitrum"):
        path = root / f"data/observations/{chain}/events.csv"
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as stream:
                out[chain] = {(row.get("address") or "").lower() for row in csv.DictReader(stream) if row.get("address")}
    tron = root / "data/observations/tron-aligned/events.csv"
    if tron.is_file():
        with tron.open(encoding="utf-8-sig", newline="") as stream:
            out["tron"] = {(row.get("address") or "").lower() for row in csv.DictReader(stream) if row.get("address")}
    return {chain: addresses for chain, addresses in out.items() if addresses}


def is_ofac(datasets: set[str]) -> bool:
    return any(item.startswith(OFAC_PREFIX) for item in datasets)


def compare(wallets: dict[str, dict], addresses: dict[str, set[str]]) -> tuple[dict, list[dict]]:
    chains: dict[str, dict] = {}
    matches: list[dict] = []
    for chain, values in addresses.items():
        matched_any = matched_ofac = only_other = 0
        by_list: dict[str, int] = {}
        for address in values:
            lookup = tron_hex_to_base58(address) if chain == "tron" else address
            entry = wallets.get(lookup)
            if not entry:
                continue
            matched_any += 1
            ofac = is_ofac(entry["lists"])
            matched_ofac += 1 if ofac else 0
            only_other += 0 if ofac else 1
            for dataset in entry["lists"]:
                by_list[dataset] = by_list.get(dataset, 0) + 1
            matches.append({"chain": chain, "address": address, "display_address": lookup,
                            "caption": entry["caption"], "lists": ";".join(sorted(entry["lists"])),
                            "entity_id": entry["entity_id"]})
        chains[chain] = {
            "addresses": len(values),
            "matched_any": matched_any,
            "matched_ofac": matched_ofac,
            "matched_only_other_lists": only_other,
            "matched_share_pct": round(100 * matched_any / len(values), 3) if values else None,
            "by_list": dict(sorted(by_list.items(), key=lambda kv: -kv[1])),
        }
    matches.sort(key=lambda row: (row["chain"], row["display_address"]))
    return chains, matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanctions", type=Path,
                        default=ROOT / "data/raw/sanctions/sanctions_crypto_wallets.csv")
    parser.add_argument("--summary", type=Path,
                        default=ROOT / "data/raw/sanctions/sanctions_crypto_wallets.summary.json")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "data/observations/expansion/sanctions_multi_list.json")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if not args.sanctions.is_file():
        raise SystemExit("sanctions wallet table missing; run scripts/fetch_sanctions_wallets.py")
    wallets, by_dataset = load_sanctioned(args.sanctions)
    addresses = our_addresses(args.root)
    chains, matches = compare(wallets, addresses)
    summary = json_file(args.summary) if args.summary.is_file() else {}
    ethereum_source = json_file(ROOT / "data/observations/ethereum-study/ethereum-source.json")
    cutoffs = {
        "ethereum": (ethereum_source or {}).get("utc_end_exclusive"),
        "base": max_time_in_csv(ROOT / "data/observations/base/events.csv", ["block_time_utc"]),
        "arbitrum": max_time_in_csv(ROOT / "data/observations/arbitrum/events.csv", ["block_time_utc"]),
        "tron": max_time_in_csv(ROOT / "data/observations/tron-aligned/events.csv", ["timestamp_ms"]),
    }
    cutoffs = {chain: value for chain, value in cutoffs.items() if value}
    report = {
        "schema_version": SCHEMA_VERSION,
        **stamps(args.output, min_time(*cutoffs.values()), by_chain=cutoffs),
        "source": {
            "url": summary.get("source_url"),
            "retrieved_at_utc": summary.get("retrieved_at_utc"),
            "raw_sha256": summary.get("raw_sha256"),
            "csv": str(args.sanctions.relative_to(ROOT)) if args.sanctions.is_relative_to(ROOT) else str(args.sanctions),
            "csv_sha256": sha256(args.sanctions),
            "wallets": len(wallets),
            "evm_wallets": summary.get("evm_wallets"),
            "tron_wallets": summary.get("tron_wallets"),
            "by_dataset": dict(sorted(by_dataset.items(), key=lambda kv: -kv[1])[:12]),
        },
        "chains": chains,
        "matches": len(matches),
        "evidence": {"csv": str(args.output.with_name("sanctions_multi_list_matches.csv").relative_to(ROOT))},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    write_csv(args.output.with_name("sanctions_multi_list_matches.csv"), MATCH_FIELDS, matches)
    for chain, block in chains.items():
        print(f"{chain}: {block['matched_any']}/{block['addresses']} matched "
              f"(OFAC {block['matched_ofac']}, non-OFAC only {block['matched_only_other_lists']})")
    print(f"wrote {args.output} (+ {len(matches)} match rows)")


if __name__ == "__main__":
    main()
