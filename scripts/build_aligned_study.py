"""Rebuild every observed event and the cutoff address ledger for one UTC period."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import re

from backfill_tron_usdt import CONTRACT, millis, tron_address
from build_study import OBSERVATIONS, read_csv, sha256
from collect_aligned_eth_balances import MULTICALL, decode_calls, encode_calls
from collect_aligned_history import END, START, TOPIC, decode_burn, month_ranges
from recon.observation import ROOT, address, json_file, write_csv, write_json

ALIGNED = OBSERVATIONS / "aligned-study"
ETH = OBSERVATIONS / "ethereum-study" / "ethereum-logs.json"
TRON = OBSERVATIONS / "tron" / "events.csv"
ACTIONS = {"blacklist_add": "freezing", "blacklist_remove": "unfreezing", "burn": "destruction",
           "AddedBlackList": "freezing", "RemovedBlackList": "unfreezing", "DestroyedBlackFunds": "destruction"}
EVENT_FIELDS = (
    "chain token contract transaction_hash log_index block_number block_time_utc month event_type address "
    "event_source destroyed_raw block_end_balance_raw block_end_balance_source "
    "tronscan_amount_raw secondary_index_amount_raw amount_evidence target_ofac_label_match"
).split()
STATE_FIELDS = ("chain token address last_transition_hash last_transition_block last_transition_time_utc "
                "last_transition_in_study event_state archived_blacklist_status cutoff_balance_raw cutoff_balance_status").split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tx(row):
    value = (row.get("transaction_hash") or row["tx_hash"]).lower().removeprefix("0x")
    require(re.fullmatch("[a-f0-9]{64}", value), "Invalid transaction hash")
    return value


def key(row):
    return tx(row), int(row["log_index"])


def unique(rows, identity, label):
    table = {identity(row): row for row in rows}
    require(len(table) == len(rows), f"Duplicate keys in {label}")
    return table


def event_identity(row):
    return row["chain"], row["token"], row["address"], row["event_type"], int(row["block_number"])


def stamp_tron(row):
    return datetime.fromtimestamp(int(row["timestamp_ms"]) / 1000, timezone.utc).isoformat()


def eth_events(inputs, pins):
    supplied = read_csv(inputs / "provided_ethereum_events.csv")
    normalized = [{**r, "event_type": ACTIONS[r["action"]], "block_time_utc": r["block_time"]} for r in supplied]
    old = unique(normalized, key, "supplied Ethereum logs")
    bounds = pins["ethereum"]
    start, end = bounds["start"]["next"]["number"], bounds["end"]["previous"]["number"]
    primary = [r for r in json_file(ETH) if start <= int(r["block_number"]) <= end]
    current = unique(primary, key, "pinned Ethereum window")
    require(current.keys() == {key(row) for row in normalized if START <= row["block_time_utc"] < END},
            "Supplied Ethereum log keys and pinned window differ")
    require(all(event_identity(row) == event_identity(old[key(row)]) for row in primary),
            "Supplied Ethereum timing data does not match the pinned events")

    balances = unique(read_csv(inputs / "provided_ethereum_balances.csv"), key, "supplied Ethereum balances")
    transitions = [r for r in normalized if r["event_type"] in {"freezing", "unfreezing"} and r["block_time_utc"] < END]
    events = []
    for row in primary:
        source = old[key(row)]
        enrich = balances.get(key(row))
        if enrich:
            require((enrich["address"], enrich["token"], int(enrich["block_number"]), ACTIONS[enrich["action"]])
                    == (row["address"], row["token"], int(row["block_number"]), row["event_type"]),
                    "Ethereum balance provenance does not identify the event")
        destroyed = None
        if row["event_type"] == "destruction":
            words = row["data"].removeprefix("0x")
            require(len(words) == 128 and words[:64] == row["address"][2:].zfill(64), "Wrong Ethereum burn ABI")
            destroyed = str(int(words[64:], 16))
            if enrich and enrich["burned_amount_raw"]:
                require(int(destroyed) == int(enrich["burned_amount_raw"]), "Ethereum burn payload differs from prior extraction")
        balance = enrich["balance_raw"] if enrich and row["event_type"] == "freezing" else None
        events.append({**row, "block_time_utc": source["block_time_utc"],
                       "event_source": "pinned_ethereum_logs_and_supplied_time",
                       "destroyed_raw": destroyed, "block_end_balance_raw": balance or None,
                       "block_end_balance_source": "supplied_archive_eth_call" if balance else None})
    return events, transitions


def tron_events(inputs, pins):
    source = [{**row, "block_time_utc": stamp_tron(row), "event_source": "pinned_trongrid_logs"}
              for row in read_csv(TRON)]
    transitions = [r for r in source if r["block_time_utc"] < END]
    events = [r for r in transitions if START <= r["block_time_utc"]]
    coverage = json_file(inputs / "tron_burn_coverage.json")
    month_index = {r["month"]: r for r in coverage["months"]}
    require(set(month_index) == {left[:7] for left, _ in month_ranges()}, "Missing TRON burn evidence month")
    burns = []
    for left, right in month_ranges():
        file = inputs / "tron_burn_pages" / (left[:7] + ".json")
        saved = json_file(file)
        entry = month_index[left[:7]]
        require(sha256(file) == entry["sha256"] and len(saved["pages"]) == entry["pages"], "TRON burn page digest differs")
        lo, hi = [millis(day + "T00:00:00+00:00") for day in (left, right)]
        require((saved["start_ms"], saved["end_ms"]) == (lo, hi), "TRON burn window differs")
        logs = [decode_burn(item, lo, hi) for page in saved["pages"] for item in page]
        require(len(logs) == entry["rows"], "TRON burn count differs")
        burns.extend({**row, "contract": CONTRACT, "event_source": "trongrid_confirmed_burn"} for row in logs)
    actual = unique(burns, key, "TRON burn dataset")
    for checked in coverage["receipt_checks"]:
        event, receipt = checked["event"], checked["receipt"]
        row = actual[key(event)]
        log = receipt["log"][row["log_index"]]
        require(receipt["id"].lower().removeprefix("0x") == tx(row) and receipt["blockNumber"] == row["block_number"]
                and log["topics"][0].lower().removeprefix("0x") == TOPIC
                and int(log["data"], 16) == int(row["destroyed_raw"])
                and tron_address(log["address"]) == tron_address(CONTRACT)
                and tron_address(log["topics"][1][-40:]) == row["address"],
                "Archived TRON receipt did not validate the burn")
    require(not burns or coverage["receipt_checks"], "TRON burns require receipt checks")
    events.extend(burns)
    start, end = pins["tron"]["start"]["next"]["number"], pins["tron"]["end"]["previous"]["number"]
    require(all(start <= int(row["block_number"]) <= end for row in events), "TRON event outside matching UTC blocks")
    return events, transitions, len(coverage["receipt_checks"])


def independent_amounts(inputs):
    scan = {}
    for page in json_file(inputs / "tronscan_blacklist.json")["pages"]:
        for r in page["data"]:
            require(r["contractAddress"] == CONTRACT and r["tokenName"] == "USDT", "TronScan token filter failed")
            k = r["transHash"].lower().removeprefix("0x"), tron_address(r["blackAddress"])
            require(k not in scan, "TronScan pagination duplicated a row")
            value = Decimal(r["num"])
            require(value >= 0 and value == value.to_integral_value(), "TronScan amount is not a nonnegative raw integer")
            scan[k] = str(int(value))
    secondary = defaultdict(set)
    for row in read_csv(inputs / "third_party_usdt_events.csv"):
        if row["event"] != "AddedBlackList" or not row["amount_usdt"]:
            continue
        chain = row["network"].lower()
        if chain not in {"ethereum", "tron"}:
            continue
        wallet = (tron_address if chain == "tron" else address)(row["address"])
        value = Decimal(row["amount_usdt"]) * 1_000_000
        require(value >= 0 and value == value.to_integral_value(), "Secondary amount exceeds supported token precision")
        secondary[chain, tx(row), wallet].add(str(int(value)))
    return scan, {key: values.pop() for key, values in secondary.items() if len(values) == 1}


def attach_evidence(rows, inputs):
    scan, secondary = independent_amounts(inputs)
    labels = {(r["chain"], r["address"].lower()) for r in read_csv(inputs / "provided_ofac_labels.csv")
              if r["chain"] in {"ethereum", "tron"}}
    counts = Counter((row["chain"], tx(row), row["address"]) for row in rows if row["event_type"] == "freezing")
    for row in rows:
        identity = row["chain"], tx(row), row["address"]
        row["target_ofac_label_match"] = (row["chain"], row["address"]) in labels
        if row["event_type"] != "freezing":
            row["amount_evidence"] = "onchain_burn_payload" if row["event_type"] == "destruction" else "not_applicable"
            continue
        if counts[identity] > 1:
            row["amount_evidence"] = "ambiguous_index_join"
            continue
        ref = secondary.get(identity) if row["token"] == "USDT" else None
        row["secondary_index_amount_raw"] = ref
        first = row.get("block_end_balance_raw")
        if row["chain"] == "tron":
            first = scan.get(identity[1:])
            row["tronscan_amount_raw"] = first
        if first is not None and ref is not None:
            status = "two_values_agree" if first == ref else "two_values_differ"
        else:
            status = "one_value" if first is not None or ref is not None else "unavailable"
        row["amount_evidence"] = status


def archive_values(inputs, ethereum):
    pin = ethereum["end"]["previous"]
    providers = ethereum["providers"]
    result = {}
    contract = json_file(ROOT / "config" / "contracts.json")["tokens"]["USDT"]["contract"]
    for path in sorted((inputs / "ethereum_reads").glob("*.json")):
        item = json_file(path)
        entries = item["wallets"]
        require(item["pin"] == pin and set(item["providers"]) == set(providers) and len(item["responses"]) == 2,
                "Ethereum state query does not match the cutoff or provider count")
        require(item["call"] == {"to": MULTICALL, "data": encode_calls(contract, entries)},
                "Ethereum state request calldata differs from the declared addresses")
        a, b = (decode_calls(value, len(entries) * 2) for value in item["responses"])
        require(a == b, "Ethereum archived responses disagree")
        for wallet, (flag, balance) in zip(entries, a):
            require(wallet not in result and flag in (0, 1), "Duplicate or invalid Ethereum state response")
            result[wallet] = flag, balance
    control = json_file(inputs / "ethereum_archive_control.json")
    require(set(control["providers"]) == set(providers)
            and control["call"] == {"to": MULTICALL, "data": encode_calls(contract, [control["address"]])},
            "Ethereum historical height control has mismatched calldata or providers")
    before, after = control["observations"]
    require(before["height"] == pin["number"] < after["height"]
            and before["expected_blacklisted"] is False and after["expected_blacklisted"] is True,
            "Ethereum historical height control does not bracket the recorded state change")
    for expected, observation in enumerate((before, after)):
        a, b = (decode_calls(value, 2) for value in observation["responses"])
        require(a == b and a[0][0] == expected, "Ethereum archive did not recover both historical control states")
    return result


def cutoff_state(transitions, archive):
    grouped = defaultdict(list)
    for row in transitions:
        grouped[row["chain"], row["token"], row["address"]].append(row)
    ledger = []
    for (chain, token, wallet), rows in sorted(grouped.items()):
        if token != "USDT" or not any(row["event_type"] == "freezing" for row in rows):
            continue
        latest_height = max(int(row["block_number"]) for row in rows)
        at_height = [row for row in rows if int(row["block_number"]) == latest_height]
        ambiguous = chain == "tron" and len({tx(row) for row in at_height}) > 1 and len({row["event_type"] for row in at_height}) > 1
        last = max(at_height, key=lambda row: int(row["log_index"]))
        state = "ambiguous_order" if ambiguous else "blacklisted" if last["event_type"] == "freezing" else "removed"
        read = archive.get(wallet) if chain == "ethereum" and state == "blacklisted" else None
        raw = str(read[1]) if read and read[0] else None
        status = "verified_balance" if raw is not None else "contract_state_differs" if read else (
            "historical_state_unavailable" if state == "blacklisted" else "event_order_ambiguous" if ambiguous else "not_eligible")
        ledger.append({"chain": chain, "token": token, "address": wallet,
                       "last_transition_hash": None if ambiguous else tx(last), "last_transition_block": latest_height,
                       "last_transition_time_utc": last["block_time_utc"], "last_transition_in_study": last["block_time_utc"] >= START,
                       "event_state": state, "archived_blacklist_status": None if read is None else bool(read[0]),
                       "cutoff_balance_raw": raw, "cutoff_balance_status": status})
    require(set(archive) <= {row["address"] for row in ledger if row["chain"] == "ethereum" and row["event_state"] == "blacklisted"},
            "Archive response contains an address outside the aligned population")
    return ledger


def summarize(events, ledger):
    metrics, months = [], [{ "month": left[:7], "ethereum_destroyed_raw": "0", "tron_destroyed_raw": "0"} for left,_ in month_ranges()]
    grouped = defaultdict(list)
    for row in events:
        grouped[row["month"], row["chain"], row["token"]].append(row)
    for month in months:
        for chain, token in (("ethereum", "USDT"), ("ethereum", "USDC"), ("tron", "USDT")):
            rows = grouped[month["month"], chain, token]
            kinds = Counter(row["event_type"] for row in rows)
            freezes = [row for row in rows if row["event_type"] == "freezing"]
            destroyed = sum(int(row["destroyed_raw"]) for row in rows if row["event_type"] == "destruction")
            metrics.append({
                "month": month["month"], "chain": chain, "token": token, "freezing_logs": kinds["freezing"],
                "unfreezing_logs": kinds["unfreezing"], "destruction_logs": kinds["destruction"],
                "unique_freeze_addresses": len({row["address"] for row in freezes}),
                "destroyed_raw": str(destroyed) if token == "USDT" else None,
                "blocks_with_known_add_balance": sum(row.get("block_end_balance_raw") is not None for row in freezes),
                "tronscan_observations": sum(row.get("tronscan_amount_raw") is not None for row in freezes),
                "secondary_observations": sum(row.get("secondary_index_amount_raw") is not None for row in freezes),
                "two_values_agree": sum(row["amount_evidence"] == "two_values_agree" for row in freezes),
                "two_values_differ": sum(row["amount_evidence"] == "two_values_differ" for row in freezes),
            })
            if token == "USDT":
                month[f"{chain}_destroyed_raw"] = str(destroyed)
    stats = []
    for chain in ("ethereum", "tron"):
        entries = [row for row in ledger if row["chain"] == chain]
        active = [row for row in entries if row["event_state"] == "blacklisted"]
        verified = [row for row in entries if row["cutoff_balance_status"] == "verified_balance"]
        chain_months = [row for row in metrics if row["chain"] == chain and row["token"] == "USDT"]
        stat = {field: sum(row[field] for row in chain_months) for field in (
            "freezing_logs", "unfreezing_logs", "destruction_logs", "blocks_with_known_add_balance",
            "tronscan_observations", "secondary_observations", "two_values_agree", "two_values_differ")}
        stats.append({
            **stat, "chain": chain, "destroyed_raw": str(sum(int(row["destroyed_raw"]) for row in chain_months)),
            "cutoff_active_from_events": len(active), "cutoff_ambiguous": sum(row["event_state"] == "ambiguous_order" for row in entries),
            "cutoff_balance_verified": len(verified),
            "cutoff_state_conflicts": sum(row["cutoff_balance_status"] == "contract_state_differs" for row in entries),
            "cutoff_verified_balance_raw": str(sum(int(row["cutoff_balance_raw"]) for row in verified)) if verified else None,
        })
    return metrics, months, stats


def build(folder=ALIGNED, output=None):
    inputs = folder / "inputs"
    output = output or folder
    provenance = json_file(inputs / "supplied_sources.json")
    require({name: sha256(inputs / name) for name in provenance["projection"]} == provenance["projection"],
            "Supplied Ethereum projection hash mismatch")
    pins = {chain: json_file(inputs / f"{chain}_bounds.json") for chain in ("ethereum", "tron")}
    for chain in pins.values():
        for name, when in (("start", START), ("end", END)):
            left, right = (chain[name][key] for key in ("previous", "next"))
            require(left["number"] + 1 == right["number"] and left["timestamp_ms"] < millis(when) <= right["timestamp_ms"],
                    "Study boundaries do not bracket the selected UTC date")
    ethereum, eth_transitions = eth_events(inputs, pins)
    tron, tron_transitions, checks = tron_events(inputs, pins)
    events = sorted(ethereum + tron, key=lambda row: (row["block_time_utc"], row["chain"], int(row["block_number"]), *key(row)))
    unique(events, lambda row: (row["chain"], *key(row)), "combined historical events")
    for row in events:
        row["transaction_hash"] = tx(row)
        row["month"] = row["block_time_utc"][:7]
    attach_evidence(events, inputs)
    ledger = cutoff_state(eth_transitions + tron_transitions, archive_values(inputs, pins["ethereum"]))
    metrics, months, stats = summarize(events, ledger)
    write_csv(output / "events.csv", EVENT_FIELDS, events)
    write_csv(output / "monthly.csv", list(metrics[0]), metrics)
    write_csv(output / "cutoff_addresses.csv", STATE_FIELDS, ledger)
    series = {("ethereum", "USDT"): "eth_usdt", ("ethereum", "USDC"): "eth_usdc", ("tron", "USDT"): "tron_usdt"}
    trend = {month["month"]: {"month": month["month"]} for month in months}
    for row in metrics:
        prefix = series[row["chain"], row["token"]]
        for action in ("freezing", "unfreezing"):
            trend[row["month"]][f"{prefix}_{action}"] = row[f"{action}_logs"]
    trend_totals = {field: sum(row[field] for row in trend.values())
                    for field in next(iter(trend.values())) if field != "month"}
    payload = {"trend": list(trend.values()), "trend_totals": trend_totals, "start_utc": START, "end_exclusive_utc": END, "months": months, "chains": stats,
               "events": len(events), "cutoff_rows": len(ledger), "tron_burn_receipt_checks": checks,
               "cutoff_blocks": {k: v["end"]["previous"] for k, v in pins.items()}, "decimals": 6}
    write_json(output / "summary.json", payload)
    hashes = {path.relative_to(inputs).as_posix(): sha256(path) for path in sorted(inputs.rglob("*")) if path.is_file()}
    write_json(output / "manifest.json", {
        "start_utc": START, "end_exclusive_utc": END, "inputs": hashes,
        "external_snapshots": {"pinned_ethereum_logs": sha256(ETH), "pinned_tron_logs": sha256(TRON)},
        "outputs": {name: sha256(output / name) for name in ("events.csv", "monthly.csv", "cutoff_addresses.csv", "summary.json")},
    })
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ALIGNED)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = build(args.folder, args.output)
    print(f"{result['events']:,} observed events, {len(result['months'])} months, {result['cutoff_rows']:,} cutoff-address rows")
    for chain in result["chains"]:
        print(chain)
