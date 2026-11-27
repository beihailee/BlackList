"""Compare historical Ethereum event addresses with dated public exchange wallets."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from recon.observation import ROOT, address, write_csv, write_json


def observed_date(row):
    if row.get("block_timestamp"):
        return datetime.fromtimestamp(int(row["block_timestamp"]), timezone.utc).date()
    time = datetime.fromisoformat(row["block_time_utc"].replace("Z", "+00:00"))
    if time.tzinfo is None:
        raise ValueError("Event timestamp requires an explicit UTC offset")
    return time.astimezone(timezone.utc).date()


def run(events_path, labels_path, output):
    with labels_path.open(encoding="utf-8", newline="") as stream:
        catalog = list(csv.DictReader(stream))
    if not catalog:
        raise ValueError("No exchange labels supplied")
    labels = {}
    for label in catalog:
        addr = address(label["address"])
        if (label["chain"] != "ethereum" or not label["exchange"] or not label["label_date_basis"]
                or urlsplit(label["source_url"]).scheme != "https"):
            raise ValueError("Only sourced, dated Ethereum wallet labels are accepted")
        day = date.fromisoformat(label["label_date"])
        labels.setdefault(addr, []).append((day, label))
    if events_path.suffix == ".json":
        events = json.loads(events_path.read_text(encoding="utf-8"))
        if not isinstance(events, list):
            raise ValueError("Expected a historical Ethereum log list")
    else:
        with events_path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if not {"address", "block_number"}.issubset(reader.fieldnames or ()):
                raise ValueError("Supply an Ethereum observation CSV or the pinned core events.csv")
            events = list(reader)
    results = []
    for row in events:
        if row.get("chain", "ethereum") != "ethereum" or row.get("chain_id", "1") != "1":
            raise ValueError("Event file contains a non-Ethereum row")
        addr = address(row["address"])
        history = labels.get(addr, [])
        day = observed_date(row) if row.get("block_timestamp") or row.get("block_time_utc") else None
        if history and day is None:
            raise ValueError("Resolve the block timestamp before applying a historical label")
        # Same-day disclosures have day precision. Only strictly earlier dates qualify.
        known = [(published, label) for published, label in history if published < day]
        exchanges = sorted({label["exchange"] for _, label in known})
        if len(exchanges) > 1:
            status = "ambiguous_owner"
        elif exchanges:
            status = "matched_disclosed_wallet"
        elif history:
            status = "label_not_earlier"
        else:
            status = "unmatched"
        results.append({
            "transaction_hash": row.get("transaction_hash") or row["tx_hash"],
            "log_index": row["log_index"], "block_number": int(row["block_number"]),
            "event_date": day.isoformat() if day else "", "token": row.get("token") or row["token_symbol"],
            "event_type": row.get("event_type") or row["event_class"],
            "address": addr, "status": status, "exchange": "|".join(exchanges),
            "label_dates": "|".join(sorted({d.isoformat() for d, _ in known})),
            "label_date_bases": "|".join(sorted({label["label_date_basis"] for _, label in known})),
            "wallet_types": "|".join(sorted({label["wallet_type"] for _, label in known})),
            "source_urls": "|".join(sorted({label["source_url"] for _, label in known})),
        })
    fields = ("transaction_hash log_index block_number event_date token event_type address status exchange "
              "label_dates label_date_bases wallet_types source_urls").split()
    write_csv(output / "wallet_matches.csv", fields, results)
    counts = Counter(row["status"] for row in results)
    match = counts["matched_disclosed_wallet"]
    write_json(output / "summary.json", {
        "scope": "event address overlap with dated, publicly disclosed exchange wallets",
        "event_file": events_path.name, "event_input_sha256": hashlib.sha256(events_path.read_bytes()).hexdigest(),
        "labels_sha256": hashlib.sha256(labels_path.read_bytes()).hexdigest(),
        "event_count": len(events), "match_status_counts": dict(counts),
        "event_match_rate": match / len(events) if events else None,
        "first_event_block": min((row["block_number"] for row in results), default=None),
        "last_event_block": max((row["block_number"] for row in results), default=None),
        "label_counts_by_exchange": dict(Counter(label["exchange"] for label in catalog)),
        "exchange_transfer_analysis": "not_reportable_using_reserve_wallet_overlap",
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=ROOT / "config/exchange_wallet_pilot.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/exchanges")
    args = parser.parse_args()
    run(args.events, args.labels, args.output)
    print((args.output / "summary.json").read_text())


if __name__ == "__main__":
    main()
