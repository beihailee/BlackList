#!/usr/bin/env python3
"""Assemble the offline "expansion" overlay for the local research dashboard.

The pinned study (`data/observations/{review,comparison,aligned-study}`) answers the
Ethereum/TRON questions. This overlay adds the 2026-11 expansion evidence without
touching that contract:

* Base / Arbitrum USDC blacklist events (Dune import) with monthly series;
* 2026-10-01 cutoff balances for the addresses still frozen at the cutoff;
* dated CEX wallet-label coverage and its overlap with freeze events;
* OFAC-matched and 2026-10-29-cluster pre-freeze exchange outflows.

Every artifact is optional. A missing file degrades that block to ``null`` and a
human-readable warning instead of failing the request, so the dashboard keeps
working in a fresh clone where ``data/`` is not shipped. Digests are recomputed
from the files on disk and compared with the declared values, so a stale or
swapped artifact shows up as an explicit integrity mismatch rather than a silent
number change.

Usage::

    python3 scripts/expansion_overview.py --write      # data/observations/expansion/overview.json
    python3 scripts/expansion_overview.py --summary    # compact console report
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from recon.observation import ROOT, utc_now, write_json

SCHEMA_VERSION = "evm_expansion_overview.v1"
CHAINS = ("base", "arbitrum")
DEFAULT_DECIMALS = 6
TOP_CUTOFF_ADDRESSES = 5
TOP_LABEL_ENTITIES = 12
RAW_LIMIT = 10

SEC = {
    "chain_config": Path("config/chains.json"),
    "labels_csv": Path("data/raw/exchange_labels/exchange_labels.csv"),
    "labels_summary": Path("data/raw/exchange_labels/exchange_labels.summary.json"),
    "outflows_summary": Path("data/observations/expansion/exchange_outflows.summary.json"),
    "outflows_csv": Path("data/observations/expansion/exchange_outflows.csv"),
    "trackers_manifest": Path("data/observations/trackers/manifest.json"),
    "tron_events": Path("data/observations/tron-aligned/events.csv"),
    "tron_summary": Path("data/observations/tron-aligned/summary.json"),
    "tron_receipts": Path("data/observations/tron-aligned/receipt_sample.csv"),
    "aligned_reference": Path("config/aligned_study_reference.json"),
    "second_source": Path("data/observations/expansion/second_source/comparison.json"),
    "tracker_coverage": Path("data/observations/expansion/tracker_coverage.json"),
    "sanctions_multi": Path("data/observations/expansion/sanctions_multi_list.json"),
    "court_dockets": Path("data/observations/expansion/court_dockets.json"),
    "outflow_sensitivity": Path("data/observations/expansion/outflow_window_sensitivity.json"),
    "wallet_graph": Path("data/observations/expansion/wallet_graph.json"),
    "exchange_entities": Path("data/observations/expansion/exchange_outflow_entities.csv"),
    "exchange_entities_meta": Path("data/observations/expansion/exchange_outflow_entities.meta.json"),
    "post_unfreeze": Path("data/observations/expansion/post_unfreeze_outflows.csv"),
    "post_unfreeze_meta": Path("data/observations/expansion/post_unfreeze_outflows.meta.json"),
    "l2_prefreeze": Path("data/observations/expansion/l2_prefreeze_outflows.csv"),
    "l2_prefreeze_meta": Path("data/observations/expansion/l2_prefreeze_outflows.meta.json"),
    "exchange_daily": Path("data/observations/expansion/exchange_daily_series.csv"),
    "exchange_daily_meta": Path("data/observations/expansion/exchange_daily_series.meta.json"),
    "deposit_labels": Path("data/observations/expansion/deposit_labels.csv"),
    "deposit_labels_meta": Path("data/observations/expansion/deposit_labels.meta.json"),
    "core_relabeled": Path("data/observations/expansion/core_relabeled.json"),
    "dune_deep_dive": Path("data/observations/expansion/dune_deep_dive.json"),
    "aligned_events": Path("data/observations/aligned-study/events.csv"),
    "eth_block_times": Path("data/observations/expansion/ethereum_log_times.json"),
    "ethereum_logs": Path("data/observations/ethereum-study/ethereum-logs.json"),
}


def _paths(chain: str) -> dict[str, Path]:
    base = Path("data/observations") / chain
    return {
        "summary": base / "summary.json",
        "events": base / "events.csv",
        "manifest": base / "manifest.json",
        "cutoff_summary": base / "cutoff_balances_summary.json",
        "cutoff_csv": base / "cutoff_balances.csv",
    }


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def token_str(raw: int, decimals: int = DEFAULT_DECIMALS) -> str:
    return str(Decimal(raw) / (Decimal(10) ** decimals))


def _event_date(value: str) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _months(first: str, last: str) -> list[str]:
    """Inclusive month range ``2024-02`` .. ``2026-09``."""
    start, stop = (datetime.strptime(m, "%Y-%m").date() for m in (first, last))
    months, cursor = [], start
    while cursor <= stop:
        months.append(cursor.strftime("%Y-%m"))
        cursor = date(cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1)
    return months


def monthly_series(events: list[dict]) -> list[dict]:
    buckets: dict[str, Counter] = defaultdict(Counter)
    addresses: dict[str, set] = defaultdict(set)
    for row in events:
        day = _event_date(row.get("block_time_utc", ""))
        if day is None:
            continue
        month = day.strftime("%Y-%m")
        buckets[month][row.get("event_type", "unknown")] += 1
        if row.get("address"):
            addresses[month].add(row["address"].lower())
    if not buckets:
        return []
    return [
        {
            "month": month,
            "freezing": buckets[month]["freezing"],
            "unfreezing": buckets[month]["unfreezing"],
            "addresses": len(addresses[month]),
        }
        for month in _months(min(buckets), max(buckets))
    ]


def cutoff_block(csv_rows: list[dict], declared: dict | None) -> dict | None:
    """Summarize the cutoff balances, preferring the collector's own summary."""
    if not csv_rows and not declared:
        return None
    balances = []
    for row in csv_rows:
        try:
            raw = int(row.get("balance_raw") or 0)
        except ValueError:
            continue
        balances.append({"address": (row.get("address") or "").lower(), "raw": raw,
                         "status": (row.get("status") or "").strip()})
    complete = [b for b in balances if b["status"] == "complete"]
    nonzero = sorted((b for b in complete if b["raw"] > 0), key=lambda b: -b["raw"])
    decimals = int((declared or {}).get("decimals", DEFAULT_DECIMALS) or DEFAULT_DECIMALS)
    total_raw = sum(b["raw"] for b in complete)
    block = {
        "cutoff": (declared or {}).get("cutoff", ""),
        "cutoff_block": (declared or {}).get("cutoff_block"),
        "cutoff_block_time_utc": (declared or {}).get("cutoff_block_time_utc", ""),
        "addresses": (declared or {}).get("addresses", len(balances)),
        "complete": (declared or {}).get("complete", len(complete)),
        "zero_balance": (declared or {}).get("zero_balance", sum(1 for b in complete if b["raw"] == 0)),
        "unavailable": (declared or {}).get("unavailable", len(balances) - len(complete)),
        "nonzero": len(nonzero),
        "total_token": (declared or {}).get("total_token") or token_str(total_raw, decimals),
        "top_addresses": [
            {"address": b["address"], "balance_token": token_str(b["raw"], decimals)} for b in nonzero[:TOP_CUTOFF_ADDRESSES]
        ],
    }
    declared_total = (declared or {}).get("total_token")
    if declared_total is not None and balances:
        block["total_matches_rows"] = (Decimal(str(declared_total)) - Decimal(total_raw) / (Decimal(10) ** decimals)).copy_abs() < Decimal("1e-9")
    return block


def chain_block(root: Path, chain: str, config: dict) -> dict:
    paths = {name: root / path for name, path in _paths(chain).items()}
    summary = _json(paths["summary"]) or {}
    manifest = _json(paths["manifest"]) or {}
    cutoff_summary = _json(paths["cutoff_summary"]) or {}
    events = _rows(paths["events"])
    balances = _rows(paths["cutoff_csv"])
    settings = config.get(chain, {})
    freezing = summary.get("event_counts", {}).get("freezing")
    unfreezing = summary.get("event_counts", {}).get("unfreezing")
    if freezing is None or unfreezing is None:
        counts = Counter(row.get("event_type", "") for row in events)
        freezing = counts.get("freezing", 0)
        unfreezing = counts.get("unfreezing", 0)
    declared_events_sha = cutoff_summary.get("events_sha256") or manifest.get("events_sha256")
    actual_events_sha = sha256(paths["events"]) if events else None
    declared_balances_sha = cutoff_summary.get("balances_sha256")
    actual_balances_sha = sha256(paths["cutoff_csv"]) if balances else None
    return {
        "chain": chain,
        "chain_id": summary.get("chain_id", settings.get("chain_id")),
        "token": summary.get("token", settings.get("token", "USDC")),
        "decimals": int(settings.get("decimals", DEFAULT_DECIMALS)),
        "contract": summary.get("contract", settings.get("contract", "")),
        "events": summary.get("events", len(events)),
        "freezing": freezing,
        "unfreezing": unfreezing,
        "unique_addresses": summary.get("unique_addresses"),
        "first_block": summary.get("first_block"),
        "last_block": summary.get("last_block"),
        "first_time_utc": summary.get("first_time_utc"),
        "last_time_utc": summary.get("last_time_utc"),
        "monthly": monthly_series(events),
        "cutoff": cutoff_block(balances, cutoff_summary or None),
        "integrity": {
            "events_sha256_declared": declared_events_sha,
            "events_sha256_actual": actual_events_sha,
            "events_sha256_match": None if not (declared_events_sha and actual_events_sha)
            else declared_events_sha == actual_events_sha,
            "balances_sha256_declared": declared_balances_sha,
            "balances_sha256_actual": actual_balances_sha,
            "balances_sha256_match": None if not (declared_balances_sha and actual_balances_sha)
            else declared_balances_sha == actual_balances_sha,
        },
        "source": {
            "execution_id": ((manifest.get("source") or {}).get("execution_id") or cutoff_summary.get("execution_id")),
            "query_url": (manifest.get("source") or {}).get("url"),
        },
    }


def _aligned_event_times(root: Path) -> dict[tuple[str, int], str]:
    """(tx, log_index) -> block time, used to date the pinned Ethereum log list."""
    path = root / SEC["aligned_events"]
    if not path.is_file():
        return {}
    times = {}
    for row in _rows(path):
        key = ((row.get("transaction_hash") or "").lower(), int(row.get("log_index") or 0))
        stamp = (row.get("block_time_utc") or "").strip()
        if stamp:
            times[key] = stamp
    return times


def _ethereum_logs(root: Path) -> list[dict]:
    """Optional Ethereum log list, used only to widen the label-overlap check."""
    data = _json(root / SEC["ethereum_logs"])
    if not isinstance(data, list):
        return []
    aligned = _aligned_event_times(root)
    supplement = ((_json(root / SEC["eth_block_times"]) or {}).get("blocks") or {})
    rows = []
    for item in data:
        if not isinstance(item, dict) or "address" not in item:
            continue
        stamp = item.get("block_time_utc") or ""
        if not stamp and item.get("block_timestamp"):
            try:
                stamp = datetime.fromtimestamp(int(item["block_timestamp"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except (TypeError, ValueError, OSError):
                stamp = ""
        if not stamp:
            key = ((item.get("transaction_hash") or "").lower(), int(item.get("log_index") or 0))
            stamp = aligned.get(key, "")
        if not stamp:
            stamp = str((supplement.get(str(item.get("block_number"))) or {}).get("block_time_utc") or "")
        rows.append({"chain": "ethereum", "address": str(item["address"]).lower(),
                     "block_time_utc": stamp, "event_type": item.get("event_type", "freezing")})
    return rows


def exchange_labels_block(root: Path, events_by_chain: dict[str, list[dict]]) -> dict | None:
    path = root / SEC["labels_csv"]
    rows = _rows(path)
    declared = _json(root / SEC["labels_summary"]) or {}
    if not rows:
        return None
    labels: dict[str, dict[str, dict]] = defaultdict(dict)
    entities: Counter = Counter()
    entity_chains: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        chain = (row.get("chain") or "").strip().lower()
        addr = (row.get("address") or "").strip().lower()
        if not chain or not addr:
            continue
        entities[row.get("entity") or "unknown"] += 1
        entity_chains[row.get("entity") or "unknown"][chain] += 1
        labels[chain].setdefault(addr, {})["label_date"] = (row.get("label_date") or "").strip()
    overlap = {}
    for chain in ("ethereum", *CHAINS):
        chain_events = events_by_chain.get(chain, [])
        freeze_rows = [row for row in chain_events if (row.get("event_type") or "freezing") == "freezing"]
        if not freeze_rows:
            overlap[chain] = {"status": "events_unavailable", "checked_events": 0,
                              "freezing_events": None, "addresses": None}
            continue
        hits, hit_addresses = 0, set()
        catalog = labels.get(chain, {})
        for row in freeze_rows:
            addr = (row.get("address") or "").lower()
            known = catalog.get(addr)
            if not known:
                continue
            label_date = _event_date(known.get("label_date", ""))
            event_date = _event_date(row.get("block_time_utc", ""))
            if label_date is None or event_date is None:
                continue
            if label_date < event_date:
                hits += 1
                hit_addresses.add(addr)
        overlap[chain] = {"status": "computed", "checked_events": len(freeze_rows),
                          "freezing_events": hits, "addresses": len(hit_addresses)}
    top = [
        {"entity": entity, "labels": count, "by_chain": dict(entity_chains[entity])}
        for entity, count in entities.most_common(TOP_LABEL_ENTITIES)
    ]
    actual_sha = sha256(path)
    return {
        "labels": declared.get("labels", len(rows)),
        "dated_labels": declared.get("dated_labels", sum(1 for r in rows if (r.get("label_date") or "").strip())),
        "undated_labels": declared.get("undated_labels", sum(1 for r in rows if not (r.get("label_date") or "").strip())),
        "unique_addresses": len({addr for catalog in labels.values() for addr in catalog}),
        "unique_chain_addresses": len({(chain, addr) for chain, catalog in labels.items() for addr in catalog}),
        "by_chain": declared.get("by_chain") or {chain: len(catalog) for chain, catalog in labels.items()},
        "entities": top,
        "overlap": overlap,
        "date_rule": declared.get("date_rule", "only label_date < event_date participates in the dated main analysis"),
        "source": {
            "path": str(SEC["labels_csv"]),
            "sha256": actual_sha,
            "declared_sha256": declared.get("output_sha256"),
            "sha256_matches": None if not declared.get("output_sha256") else declared["output_sha256"] == actual_sha,
            "generated_at_utc": declared.get("generated_at_utc"),
        },
    }


def _ranking(rows: list[dict], field: str, limit: int, *, positive_only: bool = True) -> list[dict]:
    def value(row: dict) -> int:
        try:
            return int(row.get(field) or 0)
        except ValueError:
            return 0

    ranked = sorted((row for row in rows if not positive_only or value(row) > 0), key=value, reverse=True)
    return [
        {
            "address": (row.get("address") or "").lower(),
            "token": row.get("token", ""),
            "freeze_time_utc": row.get("freeze_time_utc", ""),
            "gross_1d_token": row.get("gross_1d_token", "0"),
            "gross_7d_token": row.get("gross_7d_token", "0"),
            "labeled_1d_token": row.get("labeled_1d_token", "0"),
            "labeled_7d_token": row.get("labeled_7d_token", "0"),
            "transfer_count": int(row.get("transfer_count") or 0),
        }
        for row in ranked[:limit]
    ]


def outflows_block(root: Path) -> dict | None:
    summary_path = root / SEC["outflows_summary"]
    summary = _json(summary_path)
    if not summary:
        return None
    csv_path = root / SEC["outflows_csv"]
    rows = _rows(csv_path)
    by_cohort: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_cohort[row.get("cohort", "")].append(row)
    return {
        "schema_version": summary.get("schema_version", ""),
        "generated_at_utc": summary.get("generated_at_utc"),
        "decimals": summary.get("decimals", DEFAULT_DECIMALS),
        "cohorts": summary.get("cohorts", {}),
        "hot_wallet": summary.get("hot_wallet"),
        "method": summary.get("method", {}),
        "executions": summary.get("executions", {}),
        "top_events": {
            "ofac_matched_starts": _ranking(by_cohort.get("ofac_matched_starts", []), "gross_7d_raw", 5),
            "oct29_2026_cluster": _ranking(
                by_cohort.get("oct29_2026_cluster", []), "gross_1d_raw",
                len(by_cohort.get("oct29_2026_cluster", [])), positive_only=False,
            ),
        },
        "source": {
            "path": str(SEC["outflows_summary"]),
            "sha256": sha256(summary_path),
            "csv_sha256": sha256(csv_path) if csv_path.is_file() else None,
            "declared_csv_sha256": summary.get("output_sha256"),
            "csv_sha256_matches": None if not (summary.get("output_sha256") and csv_path.is_file())
            else summary["output_sha256"] == sha256(csv_path),
        },
    }


def _ms_to_iso(value) -> str | None:
    try:
        millis = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(millis / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tron_monthly(events: list[dict]) -> list[dict]:
    buckets: dict[str, Counter] = defaultdict(Counter)
    addresses: dict[str, set] = defaultdict(set)
    for row in events:
        try:
            stamp = int(row.get("timestamp_ms") or 0)
        except ValueError:
            continue
        if stamp <= 0:
            continue
        month = datetime.fromtimestamp(stamp / 1000, timezone.utc).strftime("%Y-%m")
        buckets[month][row.get("event_type", "unknown")] += 1
        if row.get("address"):
            addresses[month].add(row["address"].lower())
    return [
        {"month": month, "freezing": buckets[month]["freezing"],
         "unfreezing": buckets[month]["unfreezing"], "addresses": len(addresses[month])}
        for month in sorted(buckets)
    ]


def comparison_block(reference: dict | None, actual: dict[str, int]) -> dict:
    """Compare a local re-fetch with the documented aligned-study baseline."""
    documented = (reference or {}).get("tron_usdt") or {}
    if not documented:
        return {"status": "reference_unavailable"}
    fields = {}
    for field, value in actual.items():
        expected = documented.get(field)
        if expected is None:
            continue
        fields[field] = {"expected": expected, "actual": value, "delta": value - expected,
                         "match": value == expected}
    return {
        "status": "computed",
        "reference": ((reference or {}).get("source") or {}).get("path", "docs/aligned-study.md"),
        "fields": fields,
        "match": bool(fields) and all(item["match"] for item in fields.values()),
    }


def tron_crosscheck_block(root: Path) -> dict | None:
    """TronGrid re-fetch of the aligned window, checked against the documented baseline."""
    summary = _json(root / SEC["tron_summary"])
    if not summary:
        return None
    events = _rows(root / SEC["tron_events"])
    receipts = _rows(root / SEC["tron_receipts"])
    reference = _json(root / SEC["aligned_reference"])
    counts = Counter(row.get("event_type", "") for row in events)
    freezing = int((summary.get("event_counts") or {}).get("freezing", counts.get("freezing", 0)))
    unfreezing = int((summary.get("event_counts") or {}).get("unfreezing", counts.get("unfreezing", 0)))
    events_path = root / SEC["tron_events"]
    return {
        "source": {
            "host": summary.get("source_host", "api.trongrid.io"),
            "path": str(SEC["tron_events"]),
            "sha256": sha256(events_path) if events_path.is_file() else None,
            "note": "与同窗数据集同源（TronGrid）重取：验证可复现性与回执一致性，不是第二家独立来源",
        },
        "window": {
            "start_utc": _ms_to_iso(summary.get("start_ms")),
            "end_exclusive_utc": _ms_to_iso(summary.get("requested_end_exclusive_ms")),
        },
        "events": summary.get("event_count", len(events)),
        "freezing": freezing,
        "unfreezing": unfreezing,
        "monthly": tron_monthly(events),
        "coverage": {
            "complete_requested_window": summary.get("complete_requested_window"),
            "covered_end_exclusive_utc": _ms_to_iso(summary.get("covered_end_exclusive_ms")),
            "first_block": summary.get("first_event_block"),
            "last_block": summary.get("last_event_block"),
            "error": summary.get("error"),
        },
        "receipt_checks": summary.get("receipt_checks") or {},
        "receipt_sample_rows": len(receipts),
        "comparison": comparison_block(reference, {"freezing": freezing, "unfreezing": unfreezing}),
    }


def second_source_block(root: Path) -> dict | None:
    """Single-source gap: full (Arbitrum) and sampled (Base) second-provider checks."""
    path = root / SEC["second_source"]
    data = _json(path)
    if not data:
        return None
    chains = {}
    for chain, block in (data.get("chains") or {}).items():
        agreement = block.get("agreement") or {}
        chains[chain] = {
            "mode": agreement.get("mode"),
            "provider": block.get("provider"),
            "primary_events": agreement.get("primary_events"),
            "second_events": (block.get("second") or {}).get("events"),
            "sampled": agreement.get("sampled"),
            "matched": agreement.get("matched"),
            "missing_in_second": agreement.get("missing_in_second"),
            "field_mismatch_keys": agreement.get("field_mismatch_keys"),
            "identical": agreement.get("identical"),
            "limitations": block.get("limitations"),
            "primary_sha256": (block.get("primary") or {}).get("sha256"),
            "second_sha256": (block.get("second") or {}).get("sha256"),
        }
    compared = [chain for chain, block in chains.items() if block["identical"] is not None]
    return {
        "schema_version": data.get("schema_version"),
        "generated_at_utc": data.get("generated_at_utc"),
        "chains": chains,
        "all_identical": bool(compared) and all(chains[chain]["identical"] for chain in compared),
        "source": {"path": str(SEC["second_source"]), "sha256": sha256(path) if path.is_file() else None},
    }


def wallet_graph_block(root: Path) -> dict | None:
    """C1: shared-counterparty graph clusters with OFAC entity purity."""
    path = root / SEC["wallet_graph"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["wallet_graph"]),
                             "sha256": sha256(path) if path.is_file() else None}}


def outflow_sensitivity_block(root: Path) -> dict | None:
    """A11: how the labeled-exchange share moves with the pre-freeze window."""
    path = root / SEC["outflow_sensitivity"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["outflow_sensitivity"]),
                             "sha256": sha256(path) if path.is_file() else None}}


HOT_WALLET = "0x28c6c06298d514db089934071355e5743bf21d60"
ENTITY_TOP_N = 8


def exchange_entities_block(root: Path) -> dict | None:
    """Per-exchange, hot-vs-deposit breakdown of pre-freeze outflows + prior-30d control.

    The aggregate share ("17.16% went to labeled exchanges") hides two things: which
    venue received the funds, and whether funds were sent to a deposit address (a
    user action) or a hot wallet (often internal consolidation). The Dune query
    behind this CSV also returns the 30 days *before* the pre-freeze window so the
    same cohort can serve as its own control.
    """
    path = root / SEC["exchange_entities"]
    rows = _rows(path)
    if not rows:
        return None
    meta = _json(root / SEC["exchange_entities_meta"]) or {}
    # 同一地址可能有两种币的冻结事件，gross 需要按 (cohort, subject, token) 取一次再求和
    # 查询返回两类行：row_kind=entity（按实体/标签类型）与 row_kind=total（每个种子的总流出，
    # 作为分母；没有标签的种子也有 total 行，否则份额会被高估）。
    gross30: dict[tuple[str, str, str], int] = defaultdict(int)
    gross_prior: dict[tuple[str, str, str], int] = defaultdict(int)
    labeled: dict[tuple[str, str, str], dict] = defaultdict(
        lambda: {"1d": 0, "7d": 0, "30d": 0, "prior": 0, "tx": 0, "subjects": set()})
    # 与 labeled 同结构，但只累计「种子不是 Binance 热钱包」的行，供剔除热钱包口径使用
    labeled_ex: dict[tuple[str, str, str], dict] = defaultdict(
        lambda: {"30d": 0, "prior": 0})
    for row in rows:
        cohort = row["cohort"]
        subject = (row["subject"] or "").lower()
        token = row["token"]
        if (row.get("row_kind") or "entity") == "total":
            gross30[(cohort, subject, token)] += int(row["gross_30d_raw"] or 0)
            gross_prior[(cohort, subject, token)] += int(row["gross_prior30d_raw"] or 0)
            continue
        bucket = labeled[(cohort, row["cex_name"] or "未标注", row["label_type"] or "unknown")]
        bucket["1d"] += int(row["labeled_1d_raw"] or 0)
        bucket["7d"] += int(row["labeled_7d_raw"] or 0)
        bucket["30d"] += int(row["labeled_30d_raw"] or 0)
        bucket["prior"] += int(row["labeled_prior30d_raw"] or 0)
        bucket["tx"] += int(row["labeled_tx_count"] or 0)
        bucket["subjects"].add(subject)
        if subject != HOT_WALLET:
            labeled_ex[(cohort, row["cex_name"], row["label_type"])]["30d"] += int(row["labeled_30d_raw"] or 0)
            labeled_ex[(cohort, row["cex_name"], row["label_type"])]["prior"] += int(row["labeled_prior30d_raw"] or 0)

    def cohort_totals(cohort: str, exclude_hot: bool) -> tuple[int, int]:
        total30 = sum(value for (name, subject, _), value in gross30.items()
                      if name == cohort and not (exclude_hot and subject == HOT_WALLET))
        total_prior = sum(value for (name, subject, _), value in gross_prior.items()
                          if name == cohort and not (exclude_hot and subject == HOT_WALLET))
        return total30, total_prior

    sensitivity = _json(root / SEC["outflow_sensitivity"]) or {}
    published = {
        cohort: (block.get("by_window", {}).get("30d") or {}).get("labeled_share")
        for cohort, block in (sensitivity.get("cohorts") or {}).items()
    }
    cohorts: dict[str, dict] = {}
    for cohort in sorted({row["cohort"] for row in rows}):
        total30, total_prior = cohort_totals(cohort, False)
        total30_ex, total_prior_ex = cohort_totals(cohort, True)
        entities = []
        for (name, cex, kind), bucket in labeled.items():
            if name != cohort:
                continue
            excluded = bucket["subjects"] == {HOT_WALLET}
            share = (bucket["30d"] / total30) if total30 else None
            prior_share = (bucket["prior"] / total_prior) if total_prior else None
            entities.append({
                "entity": cex, "label_type": kind,
                "labeled_30d_token": token_str(bucket["30d"]),
                "labeled_prior30d_token": token_str(bucket["prior"]),
                "share_30d": round(share, 6) if share is not None else None,
                "share_prior30d": round(prior_share, 6) if prior_share is not None else None,
                "tx": bucket["tx"], "subjects": len(bucket["subjects"]),
                "only_hot_wallet_subject": excluded,
            })
        entities.sort(key=lambda item: -float(item["labeled_30d_token"]))
        labeled30 = sum(float(item["labeled_30d_token"]) for item in entities)
        labeled_prior = sum(float(item["labeled_prior30d_token"]) for item in entities)
        labeled30_ex = sum(
            bucket["30d"] for (name, _cex, _kind), bucket in labeled_ex.items() if name == cohort
        ) / 10**DEFAULT_DECIMALS
        labeled_prior_ex = sum(
            bucket["prior"] for (name, _cex, _kind), bucket in labeled_ex.items() if name == cohort
        ) / 10**DEFAULT_DECIMALS
        kind_totals: dict[str, float] = defaultdict(float)
        for item in entities:
            kind_totals[item["label_type"]] += float(item["labeled_30d_token"])
        computed = (labeled30 / float(token_str(total30))) if total30 else None
        expected = published.get(cohort)
        cohorts[cohort] = {
            "gross_30d_token": token_str(total30),
            "gross_prior30d_token": token_str(total_prior),
            "labeled_30d_token": f"{labeled30:.6f}",
            "labeled_prior30d_token": f"{labeled_prior:.6f}",
            "labeled_share_30d": round(computed, 6) if computed is not None else None,
            "labeled_share_prior30d": round((labeled_prior / float(token_str(total_prior))), 6) if total_prior else None,
            "excluding_hot_wallet": {
                "gross_30d_token": token_str(total30_ex), "gross_prior30d_token": token_str(total_prior_ex),
                "labeled_30d_token": f"{labeled30_ex:.6f}",
                "labeled_prior30d_token": f"{labeled_prior_ex:.6f}",
                "labeled_share_30d": round(labeled30_ex / float(token_str(total30_ex)), 6) if total30_ex else None,
                "labeled_share_prior30d": round(labeled_prior_ex / float(token_str(total_prior_ex)), 6) if total_prior_ex else None,
            },
            "by_label_type": {kind: f"{value:.6f}" for kind, value in sorted(kind_totals.items())},
            "entities": entities,
            "top_entities": entities[:ENTITY_TOP_N],
            "reconcile": {
                "computed_labeled_share_30d": round(computed, 6) if computed is not None else None,
                "published_labeled_share_30d": float(expected) if expected is not None else None,
                "match": (abs(computed - float(expected)) <= 0.005)
                if computed is not None and expected is not None else None,
            },
        }
    mismatched = [name for name, block in cohorts.items() if block["reconcile"]["match"] is False]
    return {
        "schema_version": "expansion_exchange_entities.v1",
        "generated_at_utc": meta.get("saved_at_utc") or None,
        "window": "冻结前 30 天 vs 再往前 30 天（第 31–60 天）",
        "hot_wallet_excluded_from_control": HOT_WALLET,
        "cohorts": cohorts,
        "reconcile": {"mismatched": mismatched, "checked": len(cohorts)},
        "source": {"csv": str(SEC["exchange_entities"]), "sha256": sha256(path),
                   "query": "docs/dune-sql/exchange_outflow_by_entity.sql",
                   "sql_sha256": meta.get("sql_sha256"), "execution_id": meta.get("execution_id")},
    }


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    return round(ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2, 2)


def post_unfreeze_block(root: Path) -> dict | None:
    """解冻之后资金去哪了（Ethereum，解冻后 30 天 vs 解冻前 30 天）。"""
    path = root / SEC["post_unfreeze"]
    rows = _rows(path)
    if not rows:
        return None
    meta = _json(root / SEC["post_unfreeze_meta"]) or {}
    cohorts: dict[str, dict] = {}
    for row in rows:
        bucket = cohorts.setdefault(row["cohort"], {
            "events_with_activity": 0, "with_outflow_after": 0,
            "gross_after_raw": 0, "gross_before_raw": 0,
            "labeled_after_raw": 0, "labeled_before_raw": 0,
            "deposit_after_raw": 0, "hot_after_raw": 0, "tx_after": 0, "delays_hours": [],
        })
        after = int(row["gross_after_raw"] or 0)
        bucket["events_with_activity"] += 1
        bucket["with_outflow_after"] += 1 if after > 0 else 0
        bucket["gross_after_raw"] += after
        bucket["gross_before_raw"] += int(row["gross_before_raw"] or 0)
        bucket["labeled_after_raw"] += int(row["labeled_after_raw"] or 0)
        bucket["labeled_before_raw"] += int(row["labeled_before_raw"] or 0)
        bucket["deposit_after_raw"] += int(row["deposit_after_raw"] or 0)
        bucket["hot_after_raw"] += int(row["hot_after_raw"] or 0)
        bucket["tx_after"] += int(row["tx_after"] or 0)
        first = (row["first_outflow_time"] or "").strip()
        if first and first != "<nil>":
            start = datetime.fromisoformat(row["unfreeze_time"].replace(" ", "T") + "+00:00")
            end = datetime.fromisoformat(first.replace(" UTC", "+00:00").replace(" ", "T"))
            bucket["delays_hours"].append((end - start).total_seconds() / 3600)
    out: dict[str, dict] = {}
    for cohort, bucket in cohorts.items():
        gross_after = bucket["gross_after_raw"]
        gross_before = bucket["gross_before_raw"]
        labeled_after = bucket["labeled_after_raw"]
        out[cohort] = {
            "events_with_activity": bucket["events_with_activity"],
            "with_outflow_after": bucket["with_outflow_after"],
            "gross_after_token": token_str(gross_after),
            "gross_before_token": token_str(gross_before),
            "labeled_after_token": token_str(labeled_after),
            "labeled_before_token": token_str(bucket["labeled_before_raw"]),
            "labeled_share_after": round(labeled_after / gross_after, 6) if gross_after else None,
            "labeled_share_before": round(bucket["labeled_before_raw"] / gross_before, 6) if gross_before else None,
            "deposit_share_of_labeled": round(bucket["deposit_after_raw"] / labeled_after, 6) if labeled_after else None,
            "hot_share_of_labeled": round(bucket["hot_after_raw"] / labeled_after, 6) if labeled_after else None,
            "tx_after": bucket["tx_after"],
            "median_first_outflow_hours": _median(bucket["delays_hours"]),
        }
    return {
        "schema_version": "expansion_post_unfreeze.v1",
        "generated_at_utc": meta.get("saved_at_utc"),
        "window": "解冻后 30 天 vs 解冻前 30 天（Ethereum USDT/USDC）",
        "cohorts": out,
        "source": {"csv": str(SEC["post_unfreeze"]), "sha256": sha256(path),
                   "query": "docs/dune-sql/post_unfreeze_outflows.sql",
                   "sql_sha256": meta.get("sql_sha256"), "execution_id": meta.get("execution_id")},
    }


def l2_prefreeze_block(root: Path) -> dict | None:
    """Base / Arbitrum 冻结前 30 天转出：L2 标签第一次参与分析。"""
    path = root / SEC["l2_prefreeze"]
    rows = _rows(path)
    if not rows:
        return None
    meta = _json(root / SEC["l2_prefreeze_meta"]) or {}
    chains: dict[str, dict] = {}
    for row in rows:
        chain = row["chain"]
        bucket = chains.setdefault(chain, {"addresses_with_outflow": 0, "gross_30d_raw": 0,
                                           "labeled_30d_raw": 0, "entities": defaultdict(lambda: {"raw": 0, "tx": 0})})
        if (row.get("row_kind") or "") == "total":
            bucket["addresses_with_outflow"] += 1
            bucket["gross_30d_raw"] += int(row["gross_30d_raw"] or 0)
            continue
        amount = int(row["labeled_30d_raw"] or 0)
        bucket["labeled_30d_raw"] += amount
        entity = bucket["entities"][(row["cex_name"], row["label_type"])]
        entity["raw"] += amount
        entity["tx"] += int(row["tx"] or 0)
    freezing = {}
    for chain in CHAINS:
        rows_events = _rows(root / _paths(chain)["events"])
        freezing[chain] = sum(1 for row in rows_events if row.get("event_type") == "freezing")
    out: dict[str, dict] = {}
    for chain, bucket in chains.items():
        out[chain] = {
            "freezing_events": freezing.get(chain, 0),
            "addresses_with_outflow_30d": bucket["addresses_with_outflow"],
            "gross_30d_token": token_str(bucket["gross_30d_raw"]),
            "labeled_30d_token": token_str(bucket["labeled_30d_raw"]),
            "labeled_share_30d": round(bucket["labeled_30d_raw"] / bucket["gross_30d_raw"], 6)
            if bucket["gross_30d_raw"] else None,
            "entities": [
                {"entity": name, "label_type": kind, "amount_token": token_str(value["raw"]), "tx": value["tx"]}
                for (name, kind), value in sorted(bucket["entities"].items(), key=lambda kv: -kv[1]["raw"])
            ],
        }
    return {
        "schema_version": "expansion_l2_prefreeze.v1",
        "generated_at_utc": meta.get("saved_at_utc"),
        "window": "冻结前 30 天直接转出（USDC）",
        "chains": out,
        "source": {"csv": str(SEC["l2_prefreeze"]), "sha256": sha256(path),
                   "query": "docs/dune-sql/l2_prefreeze_outflows.sql",
                   "sql_sha256": meta.get("sql_sha256"), "execution_id": meta.get("execution_id")},
    }


def exchange_daily_block(root: Path) -> dict | None:
    """冻结前 60 天逐日流向曲线（按交易所实体），用于看临冻结前有无脉冲。"""
    path = root / SEC["exchange_daily"]
    rows = _rows(path)
    if not rows:
        return None
    meta = _json(root / SEC["exchange_daily_meta"]) or {}
    labeled: dict[tuple[str, int], int] = defaultdict(int)
    gross: dict[tuple[str, int], int] = defaultdict(int)
    labelled_ex: dict[tuple[str, int], int] = defaultdict(int)
    gross_ex: dict[tuple[str, int], int] = defaultdict(int)
    by_entity: dict[tuple[str, str, str], dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        cohort = row["cohort"]
        offset = int(row["day_offset"])
        if (row.get("row_kind") or "") == "total":
            value = int(row["gross_raw"] or 0)
            gross[(cohort, offset)] += value
            if (row.get("subject") or "").lower() != HOT_WALLET:
                gross_ex[(cohort, offset)] += value
            continue
        value = int(row["amount_raw"] or 0)
        labeled[(cohort, offset)] += value
        by_entity[(cohort, row["cex_name"], row["label_type"])][offset] += value
        if (row.get("subject") or "").lower() != HOT_WALLET:
            labelled_ex[(cohort, offset)] += value
    cohorts: dict[str, dict] = {}
    for cohort in sorted({key[0] for key in gross}):
        series = []
        for offset in range(-60, 1):
            total = gross.get((cohort, offset), 0)
            total_ex = gross_ex.get((cohort, offset), 0)
            lab = labeled.get((cohort, offset), 0)
            lab_ex = labelled_ex.get((cohort, offset), 0)
            series.append({
                "day": offset,
                "gross_token": token_str(total),
                "labeled_token": token_str(lab),
                "share": round(lab / total, 6) if total else None,
                "gross_token_excluding_hot_wallet": token_str(total_ex),
                "labeled_token_excluding_hot_wallet": token_str(lab_ex),
                "share_excluding_hot_wallet": round(lab_ex / total_ex, 6) if total_ex else None,
            })
        checkpoints = {str(offset): next((item for item in series if item["day"] == offset), None)
                       for offset in (-1, -3, -7, -14, -30, -60)}
        entity_series = []
        for (cohort_name, cex, kind), values in by_entity.items():
            if cohort_name != cohort or not cex:
                continue
            entity_series.append({
                "entity": cex, "label_type": kind,
                "total_token": token_str(sum(values.values())),
                "days": [{"day": day, "amount_token": token_str(values[day])}
                         for day in sorted(values)][-60:],
            })
        entity_series.sort(key=lambda item: -float(item["total_token"]))
        entity_series = entity_series[:6]
        cohorts[cohort] = {"series": series, "checkpoints": checkpoints, "top_entities": entity_series}
    return {
        "schema_version": "expansion_exchange_daily.v1",
        "generated_at_utc": meta.get("saved_at_utc"),
        "window": "冻结前 60 天（按日，day=0 为冻结当天）",
        "cohorts": cohorts,
        "source": {"csv": str(SEC["exchange_daily"]), "sha256": sha256(path),
                   "query": "docs/dune-sql/exchange_daily_series.sql",
                   "sql_sha256": meta.get("sql_sha256"), "execution_id": meta.get("execution_id")},
    }


def deposit_labels_block(root: Path) -> dict | None:
    """充值地址标签回导：冻结地址里有多少本身就是交易所充值地址。"""
    path = root / SEC["deposit_labels"]
    rows = _rows(path)
    if not rows:
        return None
    meta = _json(root / SEC["deposit_labels_meta"]) or {}
    frozen = [row for row in rows if row["scope"] == "frozen_address"]
    counterparties = [row for row in rows if row["scope"] == "seed_counterparty"]
    by_chain: dict[str, int] = defaultdict(int)
    by_entity: dict[str, int] = defaultdict(int)
    for row in frozen:
        by_chain[row["blockchain"]] += 1
        by_entity[row["cex_name"]] += 1
    return {
        "schema_version": "expansion_deposit_labels.v1",
        "generated_at_utc": meta.get("saved_at_utc"),
        "frozen_addresses": {
            "total": len(frozen),
            "by_chain": dict(sorted(by_chain.items())),
            "by_entity": [{"entity": name, "count": count}
                          for name, count in sorted(by_entity.items(), key=lambda kv: -kv[1])[:12]],
            "sample": [{"chain": row["blockchain"], "address": row["address"],
                        "entity": row["cex_name"], "label_time": row["label_time"]} for row in frozen[:12]],
        },
        "seed_counterparties": {"total": len(counterparties),
                                "unique_addresses": len({row["address"] for row in counterparties})},
        "source": {"csv": str(SEC["deposit_labels"]), "sha256": sha256(path),
                   "query": "docs/dune-sql/deposit_label_export.sql",
                   "sql_sha256": meta.get("sql_sha256"), "execution_id": meta.get("execution_id")},
    }


def core_relabeled_block(root: Path) -> dict | None:
    """用 v3 标签重做的核心数据结果（D1/D2 类型拆分、持续性、批量金额权重、OFAC 金额）。"""
    path = root / SEC["core_relabeled"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["core_relabeled"]),
                             "sha256": sha256(path) if path.is_file() else None}}


def dune_deep_dive_block(root: Path) -> dict | None:
    """Dune 离线导出的深度分析（图聚类/混币器/合约/诈骗标签）。"""
    path = root / SEC["dune_deep_dive"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["dune_deep_dive"]),
                             "sha256": sha256(path) if path.is_file() else None}}


def court_dockets_block(root: Path) -> dict | None:
    """Systematic RECAP docket enumeration plus address mining (C4)."""
    path = root / SEC["court_dockets"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["court_dockets"]),
                             "sha256": sha256(path) if path.is_file() else None}}


def sanctions_multi_list_block(root: Path) -> dict | None:
    """Address-level match against the aggregated OpenSanctions wallet table."""
    path = root / SEC["sanctions_multi"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["sanctions_multi"]),
                             "sha256": sha256(path) if path.is_file() else None}}


def tracker_coverage_block(root: Path) -> dict | None:
    """Pinned tracker-vs-ours coverage (TronScan snapshot, both directions)."""
    path = root / SEC["tracker_coverage"]
    data = _json(path)
    if not data:
        return None
    return {**data, "file": {"path": str(SEC["tracker_coverage"]),
                             "sha256": sha256(path) if path.is_file() else None}}


def tracker_cross_check(root: Path) -> list[dict] | None:
    manifest = _json(root / SEC["trackers_manifest"])
    if not manifest:
        return None
    rows = []
    for snapshot in manifest.get("snapshots", []):
        summary = snapshot.get("summary") or {}
        rows.append({
            "source": snapshot.get("source", ""),
            "source_name": snapshot.get("source_name", ""),
            "retrieved_at_utc": snapshot.get("retrieved_at_utc", ""),
            "url": snapshot.get("url", ""),
            "rows": summary.get("rows"),
            "by_chain_id": summary.get("by_chain_id", {}),
            "by_event_type": summary.get("by_event_type", {}),
            "raw_sha256": snapshot.get("raw_sha256", ""),
        })
    return rows or None


def _watch_paths(root: Path) -> list[Path]:
    paths = [root / path for path in SEC.values()]
    for chain in CHAINS:
        paths.extend(root / path for path in _paths(chain).values())
    return paths


_CACHE: dict[str, object] = {"key": None, "value": None}


def _cache_key(root: Path) -> tuple:
    key = []
    for path in _watch_paths(root):
        try:
            stat = path.stat()
        except OSError:
            key.append((str(path), None))
        else:
            key.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(key)


def _totals(chains: dict[str, dict | None]) -> dict:
    present = [block for block in chains.values() if block]
    total = {
        "chains_present": [block["chain"] for block in present],
        "events": sum(block.get("events") or 0 for block in present),
        "freezing": sum(block.get("freezing") or 0 for block in present),
        "unfreezing": sum(block.get("unfreezing") or 0 for block in present),
        "cutoff_addresses": sum((block.get("cutoff") or {}).get("addresses") or 0 for block in present),
        "cutoff_zero_balance": sum((block.get("cutoff") or {}).get("zero_balance") or 0 for block in present),
        "cutoff_nonzero": sum((block.get("cutoff") or {}).get("nonzero") or 0 for block in present),
    }
    if present:
        total["cutoff_total_token"] = str(
            sum((Decimal((block.get("cutoff") or {}).get("total_token") or "0") for block in present), Decimal(0))
        )
    return total


def build(root: Path | str = ROOT, *, use_cache: bool = True) -> dict:
    root = Path(root)
    if use_cache:
        key = _cache_key(root)
        if _CACHE["key"] == key and _CACHE["value"] is not None:
            return _CACHE["value"]  # type: ignore[return-value]
    config = _json(root / SEC["chain_config"]) or {}
    chains = {chain: chain_block(root, chain, config) for chain in CHAINS}
    events_by_chain = {
        chain: _rows(root / _paths(chain)["events"]) for chain in CHAINS
    }
    events_by_chain["ethereum"] = _ethereum_logs(root)
    labels = exchange_labels_block(root, events_by_chain)
    outflows = outflows_block(root)
    trackers = tracker_cross_check(root)
    tron_crosscheck = tron_crosscheck_block(root)
    second_source = second_source_block(root)
    tracker_coverage = tracker_coverage_block(root)
    sanctions_multi = sanctions_multi_list_block(root)
    court_dockets = court_dockets_block(root)
    outflow_sensitivity = outflow_sensitivity_block(root)
    wallet_graph = wallet_graph_block(root)
    exchange_entities = exchange_entities_block(root)
    post_unfreeze = post_unfreeze_block(root)
    l2_prefreeze = l2_prefreeze_block(root)
    exchange_daily = exchange_daily_block(root)
    deposit_labels = deposit_labels_block(root)
    core_relabeled = core_relabeled_block(root)
    dune_deep_dive = dune_deep_dive_block(root)
    warnings = []
    for chain in CHAINS:
        block = chains[chain]
        if block["events"] == 0:
            warnings.append(f"{chain}: 未找到 {(_paths(chain)['events']).as_posix()}，该链区块留空")
        elif block["integrity"]["events_sha256_match"] is False:
            warnings.append(f"{chain}: events.csv 的 sha256 与声明值不一致")
        if block["cutoff"] is None:
            warnings.append(f"{chain}: 未找到截止余额 artifacts，截止区块留空")
        elif block["cutoff"].get("total_matches_rows") is False:
            warnings.append(f"{chain}: 截止余额合计与逐地址行不吻合")
    if labels is None:
        warnings.append("exchange labels: 未找到 canonical 标签表（先运行 scripts/import_exchange_labels.py）")
    elif labels["overlap"].get("ethereum", {}).get("status") != "computed":
        warnings.append("exchange labels: Ethereum 事件缺失，标签重叠只在 Base/Arbitrum 上计算")
    if outflows is None:
        warnings.append("outflows: 未找到 canonical 摘要（先运行 scripts/import_dune_exchange_outflows.py）")
    if wallet_graph is None:
        warnings.append("wallet_graph: 未找到转账图聚类结果"
                        "（docs/dune-sql/wallet_graph_shared_counterparties.sql + analyze_wallet_graph.py）")
    if exchange_entities is None:
        warnings.append("outflows: 未找到按交易所实体拆分的定向流出"
                        "（docs/dune-sql/exchange_outflow_by_entity.sql）")
    elif exchange_entities["reconcile"]["mismatched"]:
        warnings.append("outflows: 实体拆分口径与已发布的 30d 份额不一致："
                        + ", ".join(exchange_entities["reconcile"]["mismatched"]))
    if post_unfreeze is None:
        warnings.append("post_unfreeze: 未找到解冻后资金去向结果"
                        "（docs/dune-sql/post_unfreeze_outflows.sql）")
    if l2_prefreeze is None:
        warnings.append("l2_prefreeze: 未找到 L2 冻结前转出结果"
                        "（docs/dune-sql/l2_prefreeze_outflows.sql）")
    if exchange_daily is None:
        warnings.append("outflows: 未找到冻结前逐日流向曲线"
                        "（docs/dune-sql/exchange_daily_series.sql）")
    if deposit_labels is None:
        warnings.append("exchange labels: 未找到充值地址回导"
                        "（docs/dune-sql/deposit_label_export.sql）")
    if core_relabeled is None:
        warnings.append("core_relabeled: 未找到核心数据再分析结果"
                        "（scripts/analyze_core_with_labels.py）")
    if dune_deep_dive is None:
        warnings.append("dune_deep_dive: 未找到 Dune 深度分析结果"
                        "（scripts/analyze_dune_exports.py）")
    if outflow_sensitivity is None:
        warnings.append("outflows: 未找到窗口敏感性结果"
                        "（docs/dune-sql/outflow_window_sensitivity.sql + analyze_outflow_window_sensitivity.py）")
    if court_dockets is None:
        warnings.append("courts: 未找到 CourtListener 判决文书抽取结果"
                        "（scripts/collect_courtlistener_dockets.py）")
    if sanctions_multi is None:
        warnings.append("sanctions: 未找到多名单匹配结果"
                        "（scripts/fetch_sanctions_wallets.py + compare_sanctions_lists.py）")
    if tracker_coverage is None:
        warnings.append("tracker_coverage: 未找到 TronScan 覆盖对照"
                        "（scripts/compare_tracker_coverage.py）")
    if trackers is None:
        warnings.append("trackers: 未找到 BlockSec 快照 manifest")
    if second_source is None:
        warnings.append("second_source: 未找到第二来源复核结果"
                        "（scripts/verify_evm_second_source.py）")
    else:
        failing = [chain for chain, block in second_source["chains"].items()
                   if block["identical"] is False]
        if failing:
            warnings.append(f"second_source: {', '.join(failing)} 与第二来源不一致，见 comparison.json")
    if tron_crosscheck is None:
        warnings.append("tron: 未找到 TronGrid 同窗重取结果"
                        "（scripts/backfill_tron_usdt.py --output data/observations/tron-aligned）")
    elif tron_crosscheck["coverage"].get("complete_requested_window") is False:
        warnings.append("tron: TronGrid 重取未覆盖完整请求窗口，结果不完整")
    elif tron_crosscheck["comparison"].get("match") is False:
        warnings.append("tron: 重取计数与文档基准不一致，见 comparison 字段")
    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "chains": chains,
        "totals": _totals(chains),
        "exchange_labels": labels,
        "outflows": outflows,
        "tracker_cross_check": trackers,
        "tron_crosscheck": tron_crosscheck,
        "second_source": second_source,
        "tracker_coverage": tracker_coverage,
        "sanctions_multi_list": sanctions_multi,
        "court_dockets": court_dockets,
        "outflow_sensitivity": outflow_sensitivity,
        "wallet_graph": wallet_graph,
        "exchange_entities": exchange_entities,
        "post_unfreeze": post_unfreeze,
        "l2_prefreeze": l2_prefreeze,
        "exchange_daily": exchange_daily,
        "deposit_labels": deposit_labels,
        "core_relabeled": core_relabeled,
        "dune_deep_dive": dune_deep_dive,
        "warnings": warnings,
        "sources": [
            {
                "path": str(path.relative_to(root)) if path.is_relative_to(root) else str(path),
                "present": path.is_file(),
                "sha256": sha256(path) if path.is_file() else None,
            }
            for path in _watch_paths(root)
        ],
    }
    if use_cache:
        _CACHE["key"], _CACHE["value"] = _cache_key(root), payload
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write data/observations/expansion/overview.json")
    parser.add_argument("--summary", action="store_true", help="print a compact report")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    payload = build(args.root, use_cache=False)
    if args.write:
        output = args.root / "data/observations/expansion/overview.json"
        write_json(output, payload)
        manifest = {
            "schema_version": payload["schema_version"],
            "overview": str(output.relative_to(args.root)) if output.is_relative_to(args.root) else str(output),
            "overview_sha256": sha256(output),
            "generated_at_utc": payload["generated_at_utc"],
            "sources": payload["sources"],
            "warnings": payload["warnings"],
        }
        write_json(output.with_name("overview.manifest.json"), manifest)
        print(f"wrote {output} ({manifest['overview_sha256'][:12]}…)")
    if args.summary:
        totals = payload["totals"]
        for chain in CHAINS:
            block = payload["chains"][chain]
            cutoff = block.get("cutoff") or {}
            print(f"{chain}: {block['events']} events ({block['freezing']}/{block['unfreezing']}) "
                  f"cutoff {cutoff.get('addresses')} addresses / {cutoff.get('total_token')} {block['token']}")
        print(f"totals: {totals['events']} events, {totals.get('cutoff_total_token')} cutoff token")
        labels = payload["exchange_labels"] or {}
        print(f"labels: {labels.get('labels')} by chain {labels.get('by_chain')} overlap {labels.get('overlap')}")
        outflows = payload["outflows"] or {}
        for cohort, data in (outflows.get("cohorts") or {}).items():
            window = data["windows"]["1d"]
            print(f"outflows {cohort}: {data['events']} events, 1d labeled share {window['labeled_share']}")
        second = payload.get("second_source") or {}
        for chain, block in (second.get("chains") or {}).items():
            print(f"second-source {chain}: {block['mode']} matched={block['matched']} identical={block['identical']}")
        wg = payload.get("wallet_graph") or {}
        if wg:
            print(f"wallet-graph: {wg['totals']['clusters']} clusters / {wg['totals']['clustered_seeds']} seeds, "
                  f"purity={wg['totals']['mean_entity_purity']}")
        os_ = payload.get("outflow_sensitivity") or {}
        if os_:
            for cohort, block in os_["cohorts"].items():
                print(f"sensitivity {cohort}: " + " ".join(
                    f"{w}={block['by_window'][w]['labeled_share']}" for w in os_["windows"]))
        cd = payload.get("court_dockets") or {}
        if cd:
            t = cd["totals"]
            print(f"courts: {t['dockets']} dockets, {t['documents_scanned']} docs scanned, "
                  f"{t['unique_addresses']} addresses, {t['addresses_in_our_tables']} in our tables")
        sm = payload.get("sanctions_multi_list") or {}
        if sm:
            print("sanctions: " + ", ".join(f"{chain} {block['matched_any']}/{block['addresses']}"
                                             f" (non-OFAC {block['matched_only_other_lists']})"
                                             for chain, block in sm["chains"].items()))
        tc = payload.get("tracker_coverage") or {}
        if tc:
            print(f"tracker-coverage: {tc['coverage']['freezing_coverage_pct']}% "
                  f"({tc['coverage']['freezing_missing_in_tracker']} missing), "
                  f"tracker unmatched in window {tc['coverage']['tracker_rows_in_window_unmatched']}")
        tron = payload.get("tron_crosscheck") or {}
        if tron:
            comparison = tron.get("comparison") or {}
            print(f"tron: {tron['events']} events ({tron['freezing']}/{tron['unfreezing']}) "
                  f"receipts {tron.get('receipt_checks')} comparison {comparison.get('status')} match={comparison.get('match')}")
        for warning in payload["warnings"]:
            print(f"warning: {warning}")


if __name__ == "__main__":
    main()
