#!/usr/bin/env python3
"""Normalize dated exchange labels into ``config/exchange_labels.csv``.

Accepted input is either the canonical schema:

    chain,address,entity,label_date,label_date_basis,wallet_type,source_name,source_url,snapshot_sha256

or a Dune-style export with aliases (``blockchain``, ``exchange``/``cex_name``,
``added_date``, ``consolidation_first_block_time``, ``deposit_first_block_time``).
Every label keeps a source, URL and snapshot digest so the analysis can be
replayed offline. Undated labels are allowed but only participate in the
missing-label sensitivity (R5), never in the dated main analysis.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
from datetime import date
from pathlib import Path

from recon.observation import ROOT, utc_now, write_csv, write_json

FIELDS = (
    "chain address entity label_date label_date_basis wallet_type "
    "source_name source_url snapshot_sha256"
).split()
CHAINS = {"ethereum", "base", "arbitrum", "tron"}
BASES = {
    "official_disclosure_date",
    "label_publication_date",
    "list_snapshot_date",
    "observed_first_seen_date",
    "consolidation_first_block_time",
    "added_date",
    "deposit_first_block_time",
}
EVM_RE = re.compile(r"^0x[0-9a-f]{40}$")
TRON_RE = re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")
TRON_HEX_RE = re.compile(r"^(0x)?41[0-9a-f]{40}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalise_address(chain: str, value: str) -> str:
    text = str(value or "").strip()
    if chain == "tron":
        if TRON_RE.fullmatch(text):
            return text
        if TRON_HEX_RE.fullmatch(text.lower()):
            return text.lower().removeprefix("0x")
        raise ValueError(f"invalid TRON address: {value!r}")
    if not EVM_RE.fullmatch(text.lower()):
        raise ValueError(f"invalid EVM address: {value!r}")
    return text.lower()


def pick(row: dict, *names: str) -> str:
    for name in names:
        value = str(row.get(name, "")).strip()
        if value:
            return value
    return ""


def normalize_row(row: dict, defaults: dict) -> dict:
    chain = pick(row, "chain", "blockchain").lower()
    if chain not in CHAINS:
        raise ValueError(f"unsupported chain: {chain!r}")
    address = normalise_address(chain, pick(row, "address"))
    entity = pick(row, "entity", "exchange", "cex_name")
    raw_date = pick(row, "label_date", "added_date", "consolidation_first_block_time", "deposit_first_block_time")
    label_date = raw_date[:10] if raw_date else ""
    basis = pick(row, "label_date_basis")
    if not basis:
        if row.get("added_date"):
            basis = "added_date"
        elif row.get("consolidation_first_block_time"):
            basis = "consolidation_first_block_time"
        elif row.get("deposit_first_block_time"):
            basis = "deposit_first_block_time"
        elif label_date:
            basis = defaults.get("basis") or "label_publication_date"
    if label_date:
        date.fromisoformat(label_date)  # raises ValueError on malformed dates
    if basis and basis not in BASES:
        raise ValueError(f"unsupported label_date_basis: {basis!r}")
    if basis and not label_date:
        raise ValueError("label_date_basis requires label_date")
    source_name = pick(row, "source_name") or defaults["source_name"]
    source_url = pick(row, "source_url") or defaults["source_url"]
    snapshot = pick(row, "snapshot_sha256") or defaults["snapshot_sha256"]
    if not source_name:
        raise ValueError("missing source_name")
    if not source_url.startswith("https://"):
        raise ValueError(f"invalid source_url: {source_url!r}")
    if not SHA_RE.fullmatch(snapshot.lower()):
        raise ValueError(f"invalid snapshot_sha256: {snapshot!r}")
    return {
        "chain": chain,
        "address": address,
        "entity": entity,
        "label_date": label_date,
        "label_date_basis": basis,
        "wallet_type": pick(row, "wallet_type") or "unknown",
        "source_name": source_name,
        "source_url": source_url,
        "snapshot_sha256": snapshot.lower(),
    }


def import_labels(inputs: list[Path], output: Path, defaults: dict) -> dict:
    rows: list[dict] = []
    seen: set[tuple] = set()
    inputs_sha = {}
    for path in inputs:
        inputs_sha[str(path)] = sha256(path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise ValueError(f"{path}: empty CSV")
            for line_no, raw in enumerate(reader, start=2):
                try:
                    row = normalize_row(raw, defaults)
                except ValueError as exc:
                    raise ValueError(f"{path}:{line_no}: {exc}") from None
                key = (row["chain"], row["address"], row["label_date"], row["label_date_basis"], row["source_name"])
                if key in seen:
                    continue
                seen.add(key)
                rows.append(row)
    rows.sort(key=lambda r: (r["chain"], r["address"], r["label_date"], r["source_name"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    write_csv(output, FIELDS, rows)
    summary = {
        "schema_version": "exchange_labels.v1",
        "output": str(output),
        "output_sha256": sha256(output),
        "labels": len(rows),
        "dated_labels": sum(1 for row in rows if row["label_date"]),
        "undated_labels": sum(1 for row in rows if not row["label_date"]),
        "by_chain": {},
        "by_source": {},
        "inputs": inputs_sha,
        "generated_at_utc": utc_now(),
        "date_rule": "only label_date < event_date participates in the dated main analysis; undated labels are sensitivity-only (R5)",
    }
    for row in rows:
        summary["by_chain"][row["chain"]] = summary["by_chain"].get(row["chain"], 0) + 1
        summary["by_source"][row["source_name"]] = summary["by_source"].get(row["source_name"], 0) + 1
    write_json(output.with_suffix(".summary.json"), summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "config/exchange_labels.csv")
    parser.add_argument("--source-name", default="")
    parser.add_argument("--source-url", default="")
    parser.add_argument("--snapshot-sha256", default="")
    parser.add_argument("--basis", default="", choices=sorted(BASES | {""}))
    args = parser.parse_args()
    defaults = {
        "source_name": args.source_name,
        "source_url": args.source_url,
        "snapshot_sha256": args.snapshot_sha256,
        "basis": args.basis,
    }
    summary = import_labels(args.input, args.output, defaults)
    print(summary)


if __name__ == "__main__":
    main()
