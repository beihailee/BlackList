"""Record the supplied Ethereum time and balance inputs for offline replay."""
from __future__ import annotations

import argparse
from pathlib import Path

from build_study import OBSERVATIONS, read_csv, sha256
from collect_aligned_history import OUT
from recon.observation import ROOT, write_csv, write_json


def run(source, output):
    try:
        import pyarrow.parquet as pq
    except ImportError as error:
        raise SystemExit("Install pyarrow==26.0.1 for the optional Parquet import") from error
    event_path = source / "blacklist_events.parquet"
    balance_path = source / "balance_reconstruction.csv"
    fields = ("chain", "token", "address", "action", "tx_hash", "log_index", "block_number", "block_time", "contract")
    events = pq.read_table(event_path, columns=list(fields), filters=[("chain", "=", "ethereum")]).to_pylist()
    for row in events:
        row["block_time"] = row["block_time"].isoformat()
    keys = ("chain", "token", "address", "action", "tx_hash", "log_index", "block_number", "balance_raw", "burned_amount_raw", "endpoint_kind")
    items = sorted(read_csv(balance_path), key=lambda row: (int(row["block_number"]), int(row["log_index"])))
    write_csv(output / "provided_ethereum_events.csv", fields, events)
    write_csv(output / "provided_ethereum_balances.csv", keys, items)
    write_json(output / "supplied_sources.json", {
        "files": {p.name: sha256(p) for p in (event_path, balance_path)},
        "projection": {name: sha256(output / name) for name in ("provided_ethereum_events.csv", "provided_ethereum_balances.csv")},
        "ethereum_events": len(events), "ethereum_balance_rows": len(items),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.source, args.output)
