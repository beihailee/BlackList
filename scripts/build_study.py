"""Rebuild the fixed cross-chain research views and dated Binance match."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import date, datetime, timezone
import hashlib

from backfill_tron_usdt import tron_address
from compare_observed_events import compare
from recon.observation import ROOT, address, json_file, write_csv, write_json

OBSERVATIONS = ROOT / "data" / "observations"
WALLETS = ROOT / "config" / "binance_wallets_2022.csv"
EVIDENCE = ROOT / "config" / "binance_case_evidence.json"
MATCH_FIELDS = ("chain token event_type block_number log_index transaction_hash address "
                "event_time_utc label_date label_source timestamp_source status").split()


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def match_wallets(events, wallets, evidence):
    matches = []
    for event in events:
        key = event["chain"], address(event["address"])
        if key not in wallets:
            continue
        label = wallets[key]
        transaction_hash = event["transaction_hash"]
        time, timestamp_source = None, ""
        if event.get("timestamp_ms"):
            time = datetime.fromtimestamp(int(event["timestamp_ms"]) / 1000, timezone.utc)
            timestamp_source = "TRON confirmed event index"
        elif transaction_hash in evidence:
            support = evidence[transaction_hash]
            if int(event["block_number"]) != support["block"]:
                raise ValueError("Case block does not agree with the pinned log")
            time = datetime.fromisoformat(support["time_utc"].replace("Z", "+00:00"))
            timestamp_source = support["source"]
        if not time:
            status = "timestamp_unavailable"
        elif time.date() <= date.fromisoformat(label["label_date"]):
            status = "disclosure_not_earlier"
        else:
            status = "matched"
        matches.append({
            **event, "event_time_utc": time.isoformat() if time else "",
            "label_date": label["label_date"], "label_source": label["source_url"],
            "timestamp_source": timestamp_source, "status": status,
        })
    return matches


def build(output=None):
    ethereum = OBSERVATIONS / "ethereum-study"
    tron = OBSERVATIONS / "tron"
    if output is None:
        output = OBSERVATIONS / "comparison"
    compare(ethereum, tron, output)
    cross_chain = json_file(output / "usdt_chain_comparison.json")
    events_by_chain = {
        "ethereum": json_file(ethereum / "ethereum-logs.json"),
        "tron": read_csv(tron / "events.csv"),
    }
    wallets = {}
    for row in read_csv(WALLETS):
        chain = row["chain"]
        key = chain, tron_address(row["address"]) if chain == "tron" else address(row["address"])
        if chain not in events_by_chain or key in wallets:
            raise ValueError("Invalid chain or duplicate disclosed wallet")
        wallets[key] = row
    evidence = json_file(EVIDENCE)["transactions"]
    history = []
    counts = {}
    matches = []
    for chain, events in events_by_chain.items():
        if any(event["chain"] != chain for event in events):
            raise ValueError("Unexpected chain in the pinned study")
        keys = {(event["contract"], event["transaction_hash"], int(event["log_index"])) for event in events}
        if len(keys) != len(events):
            raise ValueError("Duplicate logs in the pinned study")
        chain_matches = match_wallets(events, wallets, evidence)
        matches.extend(chain_matches)
        eligible = [row for row in chain_matches if row["status"] == "matched"]
        counts[chain] = {
            "wallets": sum(label_chain == chain for label_chain, _ in wallets),
            "logs_scanned": len(events), "matched_logs": len(eligible),
            "matched_wallets": len({row["address"] for row in eligible}),
            "address_candidates": len(chain_matches),
        }
        for token in sorted({event["token"] for event in events}):
            subset = [event for event in events if event["token"] == token]
            totals = Counter(event["event_type"] for event in subset)
            history.append({"chain": chain, "token": token, "logs": len(subset),
                            "freezing": totals["freezing"], "unfreezing": totals["unfreezing"],
                            "destruction": totals["destruction"] if chain == "ethereum" else None})
    write_csv(output / "binance_matches.csv", MATCH_FIELDS, matches)
    write_csv(output / "binance_coverage.csv", ["chain", *counts["ethereum"]],
              ({"chain": chain, **metrics} for chain, metrics in counts.items()))
    write_csv(output / "study_counts.csv", list(history[0]), history)
    write_json(output / "study.json", {
        "window_start": cross_chain["utc_start_inclusive"],
        "window_end_exclusive": cross_chain["utc_end_exclusive"],
        "history": history, "cross_chain": cross_chain["counts"],
        "tron_receipt_checks": cross_chain["tron_source"]["receipt_checks"],
        "binance_coverage": counts, "cases": [
            {key: row[key] for key in MATCH_FIELDS} for row in matches
        ],
        "inputs_sha256": {
            "ethereum_logs": cross_chain["ethereum_source"]["logs_sha256"],
            "tron_logs": cross_chain["tron_events_sha256"],
            "binance_disclosure": sha256(WALLETS), "binance_case_evidence": sha256(EVIDENCE),
        },
    })
    return history, counts


if __name__ == "__main__":
    history, counts = build()
    for row in history:
        print(f'{row["chain"]} {row["token"]}: {row["logs"]:,} logs')
    print("Binance:", counts)
