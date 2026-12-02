#!/usr/bin/env python3
"""Re-analyse the v1/v2 Ethereum core dataset with v3 label assets.

The core dataset (5,970 events, 9,466 balance rows, 3,753 addresses) was built
before any exchange / contract / mixer labels existed. v3 added four label
assets (Dune exports + our own deposit-label export); this script joins them to
the core balances and answers questions the original analysis could not:

* how much D1 (freeze-time) and D2 (cutoff) value sits in EOAs, contracts,
  exchange deposit addresses and Tornado contracts;
* how persistence differs by address type;
* how much of the frozen value was frozen in multi-address batches
  (v2 reported this by event count only);
* how OFAC-matched events differ in locked value and designation lag.

Inputs (all local):
  data/recon/core_64c8.../events.csv
  data/derived/d2_population_full.csv
  data/recon/match_e7a3.../matches.csv
  data/raw/dune-exports/{contract_mapping,labels_for_project_addresses}.csv
  data/observations/expansion/deposit_labels.csv

Output: data/observations/expansion/core_relabeled.json
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from recon.observation import ROOT, utc_now, write_json

CORE = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20"
MATCHES = ROOT / "data/recon/match_e7a32e2a4120dccb5d5cfe1edf360766/matches.csv"
BALANCES = CORE / "balances.csv"
TARGETS = ROOT / "data/observations/extensions/contract_targets.csv"
DUNE = ROOT / "data/raw/dune-exports"
DEPOSIT = ROOT / "data/observations/expansion/deposit_labels.csv"
OUT = ROOT / "data/observations/expansion/core_relabeled.json"
SCHEMA = "core_relabeled.v1"


def rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def parse_time(value) -> datetime | None:
    if not value:
        return None
    text = str(value).replace(" UTC", "+00:00").replace("Z", "+00:00").replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def load_label_maps() -> dict:
    account_types = {}
    for row in rows(TARGETS):
        address = (row.get("address") or "").lower()
        if address:
            account_types[address] = (row.get("account_type") or "").strip().lower()
    contracts = {}
    for row in rows(DUNE / "contract_mapping.csv"):
        address = (row.get("address_hex") or "").lower()
        project = (row.get("contract_project") or "").strip()
        if address and project and project != "<nil>":
            contracts[address] = project
    deposits = {}
    for row in rows(DEPOSIT):
        if row.get("scope") == "frozen_address":
            deposits[(row.get("address") or "").lower()] = row.get("cex_name") or "exchange"
    dune_categories = {}
    for row in rows(DUNE / "labels_for_project_addresses.csv"):
        name = (row.get("label_name") or "").strip()
        if name and name != "<nil>":
            dune_categories[(row.get("address_hex") or "").lower()] = {
                "name": name, "category": (row.get("primary_category") or "").strip(),
            }
    return {"contracts": contracts, "deposits": deposits, "dune": dune_categories,
            "account_types": account_types}


def classify(address: str, maps: dict) -> tuple[str, str]:
    """Return (type, detail). EOA/contract comes from v2 eth_getCode; labels refine it."""
    address = address.lower()
    project = maps["contracts"].get(address)
    if project == "Tornado Cash":
        return "Tornado Cash 合约", project
    if address in maps["deposits"]:
        return "交易所充值地址", maps["deposits"][address]
    is_contract = maps["account_types"].get(address) in ("contract", "smart_contract")
    label = maps["dune"].get(address)
    if is_contract:
        if project:
            return "其他合约", project
        if label and label["category"]:
            return f"合约（{label['category']}）", label["name"]
        return "未标注合约", ""
    if label and label["category"]:
        return f"EOA（{label['category']}）", label["name"]
    return "EOA", ""


def load_core(maps: dict) -> tuple[list[dict], dict[str, dict]]:
    events = []
    addresses: dict[str, dict] = {}
    for row in rows(CORE / "events.csv"):
        address = (row.get("affected_address") or "").lower()
        if not address:
            continue
        kind, detail = classify(address, maps)
        event = {
            "event_id": row.get("event_id"),
            "event_class": row.get("event_class"),
            "token": row.get("token_symbol"),
            "address": address,
            "time": parse_time(row.get("block_time_utc")),
            "d1": float(row.get("balance_pre_event_token") or 0),
            "d1_missing": (row.get("balance_pre_event_token") or "") == "",
            "type": kind,
            "detail": detail,
        }
        events.append(event)
        entry = addresses.setdefault(address, {"type": kind, "detail": detail, "tokens": set(),
                                               "first_freeze": None, "last_unfreeze": None, "freezes": 0})
        entry["tokens"].add(row.get("token_symbol"))
        if event["event_class"] == "freezing":
            entry["freezes"] += 1
            if event["time"] and (entry["first_freeze"] is None or event["time"] < entry["first_freeze"]):
                entry["first_freeze"] = event["time"]
        elif event["event_class"] == "unfreezing" and event["time"]:
            if entry["last_unfreeze"] is None or event["time"] > entry["last_unfreeze"]:
                entry["last_unfreeze"] = event["time"]
    return events, addresses


def balance_blocks(events: list[dict], maps: dict) -> tuple[dict, dict]:
    """D1/D2 from the canonical balances.csv (at_freeze / at_study_cutoff)."""
    d1: dict[str, dict] = defaultdict(lambda: {"rows": 0, "addresses": set(), "amount": 0.0, "tokens": Counter()})
    d2: dict[str, dict] = defaultdict(lambda: {"rows": 0, "addresses": set(), "amount": 0.0,
                                               "tokens": Counter(), "still_frozen_rows": 0})
    for row in rows(BALANCES):
        address = (row.get("address") or "").lower()
        if not address:
            continue
        kind, _ = classify(address, maps)
        reference = row.get("balance_reference")
        if reference == "at_freeze":
            bucket = d1[kind]
            bucket["rows"] += 1
            bucket["addresses"].add(address)
            bucket["amount"] += float(row.get("balance_token") or 0)
            bucket["tokens"][row.get("token_symbol")] += 1
        elif reference == "at_study_cutoff":
            bucket = d2[kind]
            bucket["rows"] += 1
            bucket["addresses"].add(address)
            bucket["amount"] += float(row.get("balance_token") or 0)
            bucket["tokens"][row.get("token_symbol")] += 1
            if (row.get("blacklist_state_at_balance_block") or "") == "blacklisted":
                bucket["still_frozen_rows"] += 1

    def render(bucket_map: dict, total: float) -> list[dict]:
        return [
            {
                "type": kind,
                "rows": bucket["rows"],
                "addresses": len(bucket["addresses"]),
                "amount_token": round(bucket["amount"], 6),
                "share": round(bucket["amount"] / total, 6) if total else None,
                "tokens": dict(bucket["tokens"]),
                **({"still_frozen_rows": bucket["still_frozen_rows"]} if "still_frozen_rows" in bucket else {}),
            }
            for kind, bucket in sorted(bucket_map.items(), key=lambda kv: -kv[1]["amount"])
        ]

    total1 = sum(bucket["amount"] for bucket in d1.values()) or 1.0
    total2 = sum(bucket["amount"] for bucket in d2.values()) or 1.0
    return ({"total_token": round(total1, 6), "by_type": render(d1, total1)},
            {"total_token": round(total2, 6), "by_type": render(d2, total2)})


def persistence_block(addresses: dict[str, dict]) -> dict:
    by_type: dict[str, dict] = defaultdict(lambda: {"addresses": 0, "still_frozen": 0, "durations": [],
                                                    "with_unfreeze": 0})
    for entry in addresses.values():
        bucket = by_type[entry["type"]]
        bucket["addresses"] += 1
        if entry["last_unfreeze"] and entry["first_freeze"]:
            bucket["with_unfreeze"] += 1
            bucket["durations"].append((entry["last_unfreeze"] - entry["first_freeze"]).total_seconds() / 86400)
        else:
            bucket["still_frozen"] += 1

    def median(values: list[float]) -> float | None:
        if not values:
            return None
        ordered = sorted(values)
        mid = len(ordered) // 2
        return round(ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2, 2)

    return {
        "by_type": [
            {
                "type": kind,
                "addresses": bucket["addresses"],
                "still_frozen": bucket["still_frozen"],
                "still_frozen_share": round(bucket["still_frozen"] / bucket["addresses"], 6),
                "with_unfreeze": bucket["with_unfreeze"],
                "median_days_to_unfreeze": median(bucket["durations"]),
            }
            for kind, bucket in sorted(by_type.items(), key=lambda kv: -kv[1]["addresses"])
        ],
    }


def batch_block(events: list[dict]) -> dict:
    freezes = [event for event in events if event["event_class"] == "freezing" and event["time"]]
    by_second: dict[tuple, set] = defaultdict(set)
    by_day: dict[tuple, set] = defaultdict(set)
    for event in freezes:
        key = (event["token"], event["time"].replace(microsecond=0))
        by_second[key].add(event["address"])
        by_day[(event["token"], event["time"].date())].add(event["address"])

    def summary(groups: dict, label: str) -> dict:
        multi = {key for key, addresses in groups.items() if len(addresses) >= 2}
        value_multi = sum(event["d1"] for event in freezes
                          if (event["token"], event["time"].replace(microsecond=0)) in multi) \
            if label == "second" else sum(event["d1"] for event in freezes
                                          if (event["token"], event["time"].date()) in multi)
        count_multi = sum(1 for event in freezes
                          if (event["token"], event["time"].replace(microsecond=0)) in multi) \
            if label == "second" else sum(1 for event in freezes
                                          if (event["token"], event["time"].date()) in multi)
        total_value = sum(event["d1"] for event in freezes) or 1.0
        return {
            "multi_address_events": count_multi,
            "multi_address_event_share": round(count_multi / len(freezes), 6) if freezes else None,
            "multi_address_value_token": round(value_multi, 6),
            "multi_address_value_share": round(value_multi / total_value, 6),
        }

    return {"same_second": summary(by_second, "second"), "same_utc_day": summary(by_day, "day"),
            "freeze_events": len(freezes)}


def ofac_block(events: list[dict]) -> dict:
    matched = {}
    for row in rows(MATCHES):
        if row.get("match_layer") == "ofac_sdn" and row.get("match_status") == "matched":
            matched[row.get("event_id")] = parse_time(row.get("sanctions_public_timestamp"))
    freeze = [event for event in events if event["event_class"] == "freezing"]
    total = sum(event["d1"] for event in freeze) or 1.0
    matched_value = sum(event["d1"] for event in freeze if event["event_id"] in matched)
    gaps = []
    for event in freeze:
        if event["event_id"] in matched and matched[event["event_id"]] and event["time"]:
            gaps.append((event["time"] - matched[event["event_id"]]).total_seconds() / 86400)
    gaps.sort()
    buckets = {"before_designation": 0, "0_30d": 0, "30_365d": 0, "over_365d": 0}
    for gap in gaps:
        if gap < 0:
            buckets["before_designation"] += 1
        elif gap <= 30:
            buckets["0_30d"] += 1
        elif gap <= 365:
            buckets["30_365d"] += 1
        else:
            buckets["over_365d"] += 1
    return {
        "matched_events": len(matched),
        "matched_value_token": round(matched_value, 6),
        "matched_value_share": round(matched_value / total, 6),
        "median_gap_days": round(gaps[len(gaps) // 2], 2) if gaps else None,
        "gap_buckets": buckets,
        "freeze_events": len(freeze),
    }


def labeled_details(addresses: dict[str, dict], maps: dict) -> dict:
    scam = []
    for address, label in maps["dune"].items():
        if "scam" in label["category"].lower() or "phish" in label["category"].lower() or "hack" in label["category"].lower():
            entry = addresses.get(address)
            scam.append({
                "address": address, "name": label["name"], "category": label["category"],
                "freezes": entry["freezes"] if entry else 0,
                "first_freeze": entry["first_freeze"].isoformat() if entry and entry["first_freeze"] else None,
            })
    projects = Counter(entry["detail"] for entry in addresses.values() if entry["type"] == "其他合约")
    return {"scam_or_hack_labeled": scam[:20], "scam_or_hack_count": len(scam),
            "contract_projects": [{"project": name, "addresses": count} for name, count in projects.most_common(12)]}


MAPS: dict = {}


def main() -> None:
    global MAPS
    MAPS = load_label_maps()
    events, addresses = load_core(MAPS)
    d1, d2 = balance_blocks(events, MAPS)
    report = {
        "schema_version": SCHEMA,
        "generated_at_utc": utc_now(),
        "inputs": {
            "core_events": {"sha256": sha256(CORE / "events.csv")},
            "balances": {"sha256": sha256(BALANCES)},
            "contract_targets": {"sha256": sha256(TARGETS)},
            "matches": {"sha256": sha256(MATCHES)},
            "contract_mapping": {"sha256": sha256(DUNE / "contract_mapping.csv")},
            "deposit_labels": {"sha256": sha256(DEPOSIT)},
            "dune_labels": {"sha256": sha256(DUNE / "labels_for_project_addresses.csv")},
        },
        "addresses": len(addresses),
        "d1": d1,
        "d2": d2,
        "persistence": persistence_block(addresses),
        "batches": batch_block(events),
        "ofac": ofac_block(events),
        "labeled_details": labeled_details(addresses, MAPS),
    }
    write_json(OUT, report)
    print(f"wrote {OUT}")
    print(f"D1 {d1['total_token']/1e6:,.1f}M | D2 {d2['total_token']/1e6:,.1f}M | addresses {len(addresses)}")
    for row in d1["by_type"]:
        print(f"  D1 {row['type']:24s} {row['amount_token']/1e6:12,.1f}M  {row['share']:6.2%}  ({row['addresses']} addr)")
    for row in d2["by_type"]:
        print(f"  D2 {row['type']:24s} {row['amount_token']/1e6:12,.1f}M  {row['share']:6.2%}  ({row['addresses']} addr)")
    print("batches:", report["batches"])
    print("ofac:", report["ofac"])


if __name__ == "__main__":
    main()
