#!/usr/bin/env python3
"""Deeper offline analysis on the Dune-trial exports (2026-12-02).

Inputs (all under ``data/raw/dune-exports/`` unless noted):

* ``prefreeze_counterparties.csv`` – every counterparty of the 202 freeze seeds
  inside their own 30-day pre-freeze window (single transfers >= 100 units),
* ``labels_for_project_addresses.csv`` / ``seed_counterparty_labels.csv`` /
  ``cex_labels_ethereum.csv`` / ``bridge_labels_ethereum.csv`` – label tables,
* ``tornado_full_history.csv`` – full Tornado Cash deposit/withdrawal history,
* ``contract_mapping.csv`` – contract -> project attribution,
* ``owner_details.csv`` – Dune label metadata (includes scam categories),
* ``data/raw/exchange_labels/exchange_labels.csv`` – our 9,680 hot-wallet labels.

Output: ``data/observations/expansion/dune_deep_dive.json`` plus a matched
address table under ``data/observations/expansion/tornado_matched_addresses.csv``.

Usage::

    python3 scripts/analyze_dune_exports.py
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from recon.observation import ROOT, utc_now, write_csv, write_json

EXPORTS = ROOT / "data/raw/dune-exports"
OUT_DIR = ROOT / "data/observations/expansion"
SCHEMA = "dune_deep_dive.v1"
DECIMALS = 6
HOT_WALLET = "0x28c6c06298d514db089934071355e5743bf21d60"
TOP_N = 12


def rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def token(raw: int) -> float:
    return round(int(raw) / 10**DECIMALS, 6)


def load_labels() -> dict[str, dict]:
    """address -> {name, category, source}; priority bridge > deposit > hot > cex > dune."""
    labels: dict[str, dict] = {}
    for row in rows(EXPORTS / "cex_labels_ethereum.csv"):
        labels.setdefault(row["address"].lower(), {"name": row["cex_name"], "category": "CEX(addr)", "source": "cex_addresses"})
    for row in rows(ROOT / "data/raw/exchange_labels/exchange_labels.csv"):
        if row.get("chain") == "ethereum":
            labels.setdefault(row["address"].lower(), {"name": row["entity"], "category": "HotWallet", "source": "hot_wallet"})
    for row in rows(EXPORTS / "seed_counterparty_labels.csv"):
        address = row["address"].lower()
        if row["source"] == "deposit_address":
            labels[address] = {"name": row["label_name"], "category": "DepositAddress", "source": "deposit_address"}
        else:
            labels.setdefault(address, {"name": row["label_name"], "category": row["category"] or "DuneLabel", "source": "dune_label"})
    for row in rows(EXPORTS / "bridge_labels_ethereum.csv"):
        labels[row["address"].lower()] = {"name": row["bridge_name"], "category": "Bridge", "source": "bridge_label"}
    return labels


def load_our_addresses() -> tuple[dict[str, dict], set[str]]:
    """Ethereum frozen addresses (with token) and the 105 seed addresses."""
    frozen: dict[str, dict] = {}
    for row in json.loads((ROOT / "data/observations/ethereum-study/ethereum-logs.json").read_text(encoding="utf-8")):
        address = (row.get("address") or "").lower()
        if address:
            entry = frozen.setdefault(address, {"address": address, "tokens": set()})
            if row.get("token"):
                entry["tokens"].add(row["token"])
    seeds = {}
    for row in rows(ROOT / "data/observations/expansion/exchange_outflows.csv"):
        seeds.setdefault(row["address"].lower(), row["cohort"])
    return frozen, seeds


def counterparty_attribution(labels: dict[str, dict], frozen: dict[str, dict]) -> dict:
    cp_rows = rows(EXPORTS / "prefreeze_counterparties.csv")
    cohorts: dict[str, dict] = {}
    subjects: dict[tuple[str, str], dict] = {}
    for row in cp_rows:
        cohort = row["cohort"]
        amount = int(row["amount_raw"] or 0)
        address = row["counterparty_hex"].lower()
        label = labels.get(address)
        name = label["name"] if label else "Unlabeled"
        category = label["category"] if label else "Unlabeled"
        bucket = cohorts.setdefault(cohort, {
            "counterparties": 0, "total_token": 0.0, "labeled_token": 0.0,
            "by_category": defaultdict(lambda: {"amount": 0, "counterparties": 0}),
            "by_name": defaultdict(lambda: {"amount": 0, "counterparties": 0}),
        })
        bucket["counterparties"] += 1
        bucket["total_token"] += amount
        if label:
            bucket["labeled_token"] += amount
        bucket["by_category"][category]["amount"] += amount
        bucket["by_category"][category]["counterparties"] += 1
        bucket["by_name"][name]["amount"] += amount
        bucket["by_name"][name]["counterparties"] += 1
        subject = subjects.setdefault((cohort, row.get("subject", "")), {"subjects": set()})
        subject["subjects"].add(address)

    # subject-level concentration is not in this CSV; recompute per-seed totals from rows
    # (the CSV is cohort x counterparty, so only cohort-level concentration is available here)
    result = {}
    for cohort, bucket in cohorts.items():
        total = bucket["total_token"] or 1
        result[cohort] = {
            "counterparties": bucket["counterparties"],
            "total_token": token(bucket["total_token"]),
            "labeled_token": token(bucket["labeled_token"]),
            "labeled_share": round(bucket["labeled_token"] / total, 6),
            "by_category": [
                {"category": category, "amount_token": token(value["amount"]),
                 "counterparties": value["counterparties"],
                 "share": round(value["amount"] / total, 6)}
                for category, value in sorted(bucket["by_category"].items(), key=lambda kv: -kv[1]["amount"])
            ],
            "top_destinations": [
                {"name": name, "amount_token": token(value["amount"]),
                 "counterparties": value["counterparties"],
                 "share": round(value["amount"] / total, 6)}
                for name, value in sorted(bucket["by_name"].items(), key=lambda kv: -kv[1]["amount"])
                if name != "Unlabeled"
            ][:TOP_N],
        }
    return {
        "cohorts": result,
        "label_sources": {
            "deposit_address": sum(1 for label in labels.values() if label["source"] == "deposit_address"),
            "hot_wallet": sum(1 for label in labels.values() if label["source"] == "hot_wallet"),
            "bridge_label": sum(1 for label in labels.values() if label["source"] == "bridge_label"),
            "dune_label": sum(1 for label in labels.values() if label["source"] == "dune_label"),
            "cex_addresses": sum(1 for label in labels.values() if label["source"] == "cex_addresses"),
        },
    }


SANCTION_DATE = "2022-08-08"
DELIST_DATE = "2025-03-21"
ZERO = "0x0000000000000000000000000000000000000000"


def _parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.replace(" UTC", "+00:00").replace("Z", "+00:00").replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def tornado_usage(frozen: dict[str, dict], seeds: dict[str, str]) -> dict:
    our = set(frozen) | set(seeds)
    tornado_contracts = {
        row["address_hex"].lower() for row in rows(EXPORTS / "contract_mapping.csv")
        if (row.get("contract_project") or "").strip() == "Tornado Cash"
    }
    events = rows(EXPORTS / "tornado_full_history.csv")
    per: dict[str, dict] = {}
    for row in events:
        actor = (row.get("actor") or "").lower()
        recipient = (row.get("recipient") or "").lower()
        for address, role in ((actor, "actor"), (recipient, "recipient")):
            if address not in our:
                continue
            entry = per.setdefault(address, {
                "address": address, "deposits": 0, "withdrawals": 0,
                "first_utc": None, "last_utc": None, "kinds": Counter(),
                "post_sanction": 0, "post_delist": 0, "years": Counter(),
            })
            if row["kind"].endswith("deposit"):
                entry["deposits"] += 1
            else:
                entry["withdrawals"] += 1
            entry["kinds"][row["kind"]] += 1
            stamp = row["block_time"]
            parsed = _parse_utc(stamp)
            if parsed:
                entry["years"][parsed.year] += 1
                if parsed >= _parse_utc(SANCTION_DATE + "T00:00:00+00:00"):
                    entry["post_sanction"] += 1
                if parsed >= _parse_utc(DELIST_DATE + "T00:00:00+00:00"):
                    entry["post_delist"] += 1
            if stamp:
                if entry["first_utc"] is None or stamp < entry["first_utc"]:
                    entry["first_utc"] = stamp
                if entry["last_utc"] is None or stamp > entry["last_utc"]:
                    entry["last_utc"] = stamp

    # 冻结时间代理：aligned study 的 last_transition_time_utc
    freeze_proxy: dict[str, datetime] = {}
    for row in rows(ROOT / "data/observations/aligned-study/cutoff_addresses.csv"):
        if row.get("chain") == "ethereum" and row.get("last_transition_time_utc"):
            parsed = _parse_utc(row["last_transition_time_utc"])
            if parsed:
                freeze_proxy[row["address"].lower()] = parsed

    matched = []
    for address, entry in per.items():
        if address == ZERO:
            continue
        kind = "seed" if address in seeds else "frozen_address"
        is_contract = address in tornado_contracts
        is_router = entry["deposits"] + entry["withdrawals"] >= 100
        freeze = freeze_proxy.get(address)
        last = _parse_utc(entry["last_utc"])
        matched.append({
            "address": address, "role": kind, "cohort": seeds.get(address, ""),
            "deposits": entry["deposits"], "withdrawals": entry["withdrawals"],
            "total_events": entry["deposits"] + entry["withdrawals"],
            "first_utc": entry["first_utc"], "last_utc": entry["last_utc"],
            "is_tornado_contract": is_contract, "likely_router": is_router,
            "post_sanction": entry["post_sanction"], "post_delist": entry["post_delist"],
            "years": dict(sorted(entry["years"].items())),
            "days_last_before_freeze": round((freeze - last).total_seconds() / 86400, 1)
            if freeze and last else None,
        })
    matched.sort(key=lambda item: -item["total_events"])
    eoa = [item for item in matched if not item["is_tornado_contract"] and not item["likely_router"]]
    years: Counter = Counter()
    for item in eoa:
        for year, count in item["years"].items():
            years[int(year)] += count
    return {
        "history_window": {
            "first": min((row["block_time"] for row in events if row["block_time"]), default=None),
            "last": max((row["block_time"] for row in events if row["block_time"]), default=None),
            "events": len(events),
        },
        "our_addresses_checked": len(our),
        "matched_addresses": len(matched),
        "matched_eoa": len(eoa),
        "matched_routers": sum(1 for item in matched if item["likely_router"]),
        "matched_rows": matched[:200],
        "summary": {
            "seeds": sum(1 for item in eoa if item["role"] == "seed"),
            "frozen_addresses": sum(1 for item in eoa if item["role"] == "frozen_address"),
            "eoa_deposits": sum(item["deposits"] for item in eoa),
            "eoa_withdrawals": sum(item["withdrawals"] for item in eoa),
            "with_activity_after_2022_sanction": sum(1 for item in eoa if item["post_sanction"] > 0),
            "with_activity_after_2025_delisting": sum(1 for item in eoa if item["post_delist"] > 0),
            "eoa_events_by_year": dict(sorted(years.items())),
            "last_activity_within_90d_before_freeze": sum(
                1 for item in eoa if item["days_last_before_freeze"] is not None and item["days_last_before_freeze"] <= 90
            ),
            "with_freeze_proxy": sum(1 for item in eoa if item["days_last_before_freeze"] is not None),
        },
        "sanction_date": SANCTION_DATE, "delisting_date": DELIST_DATE,
    }


def contract_and_scam_profile(frozen: dict[str, dict]) -> dict:
    contracts = rows(EXPORTS / "contract_mapping.csv")
    projects = Counter(row["contract_project"] for row in contracts if row.get("contract_project") and row["contract_project"] != "<nil>")
    labels = {row["address_hex"].lower(): row for row in rows(EXPORTS / "labels_for_project_addresses.csv")}
    owner = {row["owner_key"]: row for row in rows(EXPORTS / "owner_details.csv")}
    scam = []
    categories = Counter()
    for address, row in labels.items():
        if not row.get("label_name") or row["label_name"] == "<nil>":
            continue
        category = row.get("primary_category") or "unknown"
        categories[category] += 1
        if "scam" in category.lower() or "phish" in category.lower() or "fraud" in category.lower():
            scam.append({"address": address, "name": row["label_name"], "category": category})
    token_split = Counter()
    for address, entry in frozen.items():
        for token_name in entry["tokens"]:
            token_split[token_name] += 1
    return {
        "contract_addresses": len(contracts),
        "contract_projects": [{"project": name, "count": count} for name, count in projects.most_common(TOP_N)],
        "labeled_frozen_addresses": len([1 for row in labels.values() if row.get("label_name") and row["label_name"] != "<nil>"]),
        "label_categories": [{"category": name, "count": count} for name, count in categories.most_common(TOP_N)],
        "scam_addresses": scam[:50],
        "scam_count": len(scam),
        "frozen_token_address_counts": dict(sorted(token_split.items())),
    }


def bridge_exposure(labels: dict[str, dict], frozen: dict[str, dict]) -> dict:
    bridges = {address: label["name"] for address, label in labels.items() if label["source"] == "bridge_label"}
    cp_rows = rows(EXPORTS / "prefreeze_counterparties.csv")
    total = sum(int(row["amount_raw"] or 0) for row in cp_rows)
    by_cohort: dict[str, dict] = defaultdict(lambda: {"amount": 0, "counterparties": 0})
    by_bridge: dict[tuple[str, str], dict] = defaultdict(lambda: {"amount": 0, "counterparties": 0})
    for row in cp_rows:
        address = row["counterparty_hex"].lower()
        if address not in bridges:
            continue
        amount = int(row["amount_raw"] or 0)
        bucket = by_cohort[row["cohort"]]
        bucket["amount"] += amount
        bucket["counterparties"] += 1
        bridge = by_bridge[(row["cohort"], bridges[address])]
        bridge["amount"] += amount
        bridge["counterparties"] += 1
    return {
        "bridge_labels": len(bridges),
        "cohorts": {
            cohort: {
                "amount_token": token(bucket["amount"]),
                "counterparties": bucket["counterparties"],
                "share_of_cohort_outflow": round(bucket["amount"] / total, 6) if total else None,
            }
            for cohort, bucket in by_cohort.items()
        },
        "top_bridges": [
            {"cohort": cohort, "bridge": bridge,
             "amount_token": token(value["amount"]), "counterparties": value["counterparties"]}
            for (cohort, bridge), value in sorted(by_bridge.items(), key=lambda kv: -kv[1]["amount"])[:TOP_N]
        ],
    }


def main() -> None:
    labels = load_labels()
    frozen, seeds = load_our_addresses()
    attribution = counterparty_attribution(labels, frozen)
    tornado = tornado_usage(frozen, seeds)
    contracts = contract_and_scam_profile(frozen)
    bridges = bridge_exposure(labels, frozen)
    report = {
        "schema_version": SCHEMA,
        "generated_at_utc": utc_now(),
        "inputs": {
            name: {"sha256": sha256(EXPORTS / name)}
            for name in (
                "prefreeze_counterparties.csv", "seed_counterparty_labels.csv",
                "labels_for_project_addresses.csv", "contract_mapping.csv",
                "owner_details.csv", "tornado_full_history.csv",
                "bridge_labels_ethereum.csv", "cex_labels_ethereum.csv",
            )
        },
        "counterparty_attribution": attribution,
        "tornado_usage": tornado,
        "contract_and_scam_profile": contracts,
        "bridge_exposure": bridges,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(OUT_DIR / "dune_deep_dive.json", report)
    write_csv(
        OUT_DIR / "tornado_matched_addresses.csv",
        ["address", "role", "cohort", "deposits", "withdrawals", "total_events", "first_utc", "last_utc", "is_tornado_contract"],
        tornado["matched_rows"],
    )
    print(f"wrote {OUT_DIR / 'dune_deep_dive.json'}")
    for cohort, block in attribution["cohorts"].items():
        print(f"{cohort}: labeled {block['labeled_share']:.2%} of {block['total_token']:,.0f} ({block['counterparties']} counterparties)")
        for cat in block["by_category"][:5]:
            print(f"   {cat['category']:16s} {cat['share']:6.2%}")
    summary = tornado["summary"]
    print(f"tornado: matched {tornado['matched_addresses']} addresses "
          f"(EOA {tornado['matched_eoa']}, routers {tornado['matched_routers']})")
    print(f"   EOA 中制裁后仍有活动 {summary['with_activity_after_2022_sanction']} 个、"
          f"2025 除名后 {summary['with_activity_after_2025_delisting']} 个；"
          f"冻结前 90 天内用过 Tornado {summary['last_activity_within_90d_before_freeze']}/{summary['with_freeze_proxy']}")
    print(f"   EOA 事件年份: {summary['eoa_events_by_year']}")
    print(f"contracts: {contracts['contract_addresses']} -> {contracts['contract_projects'][:4]}")
    print(f"scam-labeled frozen addresses: {contracts['scam_count']}")


if __name__ == "__main__":
    main()
