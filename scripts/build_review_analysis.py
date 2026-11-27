"""Build the review dashboard's separate analysis of the supplied October data."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from build_study import OBSERVATIONS, read_csv, sha256
from recon.observation import ROOT, json_file, write_csv, write_json

START = "2024-01-01"
END = "2026-10-01"
SERIES = {"eth_usdt": ("ethereum", "USDT"), "tron_usdt": ("tron", "USDT"),
          "eth_usdc": ("ethereum", "USDC")}
ACTIONS = {"blacklist_add": "freezing", "blacklist_remove": "unfreezing"}
FILES = ("blacklist_events.parquet", "balance_reconstruction.csv", "cutoff_balances.csv",
         "consistency_checks.csv", "address_labels.csv", "sanction_designations.csv",
         "verification_sample.csv", "verification_results.csv", "verification_summary.csv")
OUTPUT = OBSERVATIONS / "review"


def need(condition, detail):
    if not condition:
        raise ValueError(detail)


def utc_text(value):
    stamp = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
    need(stamp.tzinfo is not None, "An explicit UTC offset is required")
    return stamp.astimezone(timezone.utc).isoformat()


def event_key(row):
    return (row["chain"], row["token"], row["tx_hash"].lower().removeprefix("0x"), int(row["log_index"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        import pyarrow.parquet as pq
    except ImportError:
        parser.exit(1, "Install pyarrow==26.0.1 to rebuild from the supplied Parquet file.\n")

    def read(name):
        return read_csv(args.source / name)

    historical = pq.read_table(args.source / FILES[0], columns=[
        "chain", "token", "action", "address", "tx_hash", "log_index", "block_number", "block_time",
    ]).to_pylist()
    unique = {event_key(row): row for row in historical}
    need(len(unique) == len(historical), "Duplicate event keys in the supplied Parquet file")
    by_series = defaultdict(list)
    for row in historical:
        if row["block_time"]:
            row["block_time"] = utc_text(row["block_time"])
        by_series[row["chain"], row["token"]].append(row)

    months = [f"{year}-{month:02}" for year in range(2024, 2027) for month in range(1, 13)
              if START[:7] <= f"{year}-{month:02}" < END[:7]]
    trend = {month: {"month": month, **{f"{key}_{action}": 0 for key in SERIES for action in ACTIONS.values()}}
             for month in months}
    for series, pair in SERIES.items():
        relevant = [row for row in by_series[pair] if row["action"] in ACTIONS]
        need(relevant and all(row["block_time"] for row in relevant), f"Timestamp coverage is incomplete: {series}")
        days = [row["block_time"][:10] for row in relevant]
        need(min(days) <= START < END <= max(days), f"Trend window is outside the data span: {series}")
        for row in relevant:
            month = row["block_time"][:7]
            if month in trend:
                trend[month][f'{series}_{ACTIONS[row["action"]]}'] += 1

    balances = read("balance_reconstruction.csv")
    reconstructed_keys = {event_key(row) for row in balances}
    need(len(reconstructed_keys) == len(balances), "Duplicate balance reconstruction rows")
    for row in balances:
        source = unique.get(event_key(row))
        need(source is not None and source["address"] == row["address"] and source["action"] == row["action"]
             and int(source["block_number"]) == int(row["block_number"]), "Balance row does not match its source event")

    cutoff = read("cutoff_balances.csv")
    cutoff_pins = {int(row["pin_block"]) for row in cutoff}
    need(len(cutoff_pins) == 1, "Mixed pins in cutoff balance table")
    pin = cutoff_pins.pop()
    eligible = [row for row in balances if int(row["block_number"]) <= pin]
    latest_states, latest_events = {}, {}
    for row in sorted(eligible, key=lambda row: (int(row["block_number"]), int(row["tx_index"]), int(row["log_index"]))):
        key = row["token"], row["address"]
        latest_events[key] = row
        if row["action"] in ACTIONS:
            latest_states[key] = row
    cutoff_keys = {(row["token"], row["address"]) for row in cutoff}
    need(len(cutoff_keys) == len(cutoff), "Duplicate cutoff holders")
    for row in cutoff:
        key = row["token"], row["address"]
        previous = latest_states.get(key)
        need(row["chain"] == "ethereum" and row["last_action"] == "blacklist_add" and previous is not None
             and previous["action"] == "blacklist_add"
             and int(previous["block_number"]) == int(row["last_event_block"]),
             "Cutoff wallet does not match its last visible blacklist transition")

    balance_result = []
    for token in ("USDT", "USDC"):
        values = sorted((int(row["balance_raw"]) for row in cutoff if row["token"] == token), reverse=True)
        need(values and min(values) >= 0, f"Invalid balance values for {token}")
        total = sum(values)
        top = sum(values[:10])
        balance_result.append({
            "token": token, "wallets": len(values), "balance_raw": str(total), "decimals": 6,
            "top_10_balance_raw": str(top), "top_10_share": top / total if total else None,
        })

    labels = read("address_labels.csv")
    nominations = read("sanction_designations.csv")
    versions = sorted({row["first_seen_version"] for row in nominations})
    published = sorted({datetime.strptime(row["first_seen_published"], "%m/%d/%Y").date().isoformat()
                        for row in nominations})
    labeled_addresses = {(row["chain"], row["address"].lower()) for row in labels if row["chain"] in {"ethereum", "tron"}}
    label_coverage = []
    for chain in ("ethereum", "tron"):
        scoped = [row for row in historical if row["chain"] == chain and (chain, row["token"]) in SERIES.values()]
        needles = {key for key in labeled_addresses if key[0] == chain}
        matches = [row for row in scoped if (chain, row["address"].lower()) in needles]
        label_coverage.append({"chain": chain, "labeled_addresses": len(needles), "logs": len(scoped),
                               "matched_logs": len(matches), "matched_addresses": len({row["address"] for row in matches})})

    manual = {row["metric"]: row["value"] for row in read("verification_summary.csv")}
    manual_validations = read("verification_results.csv")
    need(int(manual["rows_checked"]) == len(manual_validations), "Manual verification summary disagrees with actual rows")
    consistency = Counter(row["classification"] for row in read("consistency_checks.csv"))
    archival_entries = json_file(ROOT / "dataset_manifest.json")["files"]
    missing_entries = [row for row in archival_entries if not (ROOT / row["path"]).is_file()]
    manifest_hashes = {row["sha256"] for row in missing_entries}
    source_hashes = {name: sha256(args.source / name) for name in FILES}
    same_files = sorted(path.name for path in args.source.iterdir()
                        if path.is_file() and sha256(path) in manifest_hashes)
    history_counts = {f"{chain}/{token}": len(rows) for (chain, token), rows in sorted(by_series.items())}
    omitted = Counter(f'{key[0]}/{latest_events[key]["action"]}' for key, state in latest_states.items()
                      if state["action"] == "blacklist_add" and key not in cutoff_keys)
    reported_population = {key for key, event in latest_events.items() if event["action"] == "blacklist_add"}
    need(reported_population == cutoff_keys, "Cutoff rows differ from the original last-event rule")
    totals = {name: sum(row[name] for row in trend.values()) for name in next(iter(trend.values())) if name != "month"}
    summary = {
        "trend": list(trend.values()), "trend_start": START, "trend_end_exclusive": END,
        "trend_totals": totals, "history_counts": history_counts,
        "supplied_logs": len(historical), "cutoff_pin": pin, "balance_groups": balance_result,
        "reconstructed_rows": len(balances), "cutoff_omissions_by_last_event": dict(omitted),
        "consistency": dict(consistency), "manual_sample": len(read("verification_sample.csv")),
        "manual_completed": len(manual_validations), "ofac_designations": len(nominations),
        "ofac_snapshot_days": published, "ofac_versions": versions, "ofac_coverage": label_coverage,
        "old_manifest_exact_matches": same_files, "old_manifest_file_count": len(missing_entries),
        "inputs_sha256": source_hashes,
    }
    write_json(args.output / "analysis.json", summary)
    write_csv(args.output / "monthly_trends.csv", list(next(iter(trend.values()))), trend.values())
    write_csv(args.output / "cutoff_concentration.csv", list(balance_result[0]), balance_result)
    print(f"{len(historical):,} supplied events, {len(months)} months, {len(cutoff):,} supplied cutoff wallets")


if __name__ == "__main__":
    main()
