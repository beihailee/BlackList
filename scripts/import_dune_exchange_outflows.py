#!/usr/bin/env python3
"""Normalize the Dune pre-freeze exchange-outflow exports into canonical artifacts.

Two cohorts are imported (see ``docs/exchange-outflow.md``):

* ``ofac_matched_starts`` - the 189 OFAC-matched freeze episode starts;
* ``oct29_2026_cluster`` - the 13 freeze events of the 2026-10-29 multi-address cluster.

The raw per-event rows are re-aggregated here instead of trusting the Dune
summary, and the result must reproduce the published Dune totals exactly. A
mismatch aborts the import, so the dashboard can never show a number that no
longer matches the recorded execution id and SQL digest.

``<nil>`` in a Dune CSV export marks a missing join result (no transfer in the
window). It is normalized to ``0`` and that rule is recorded in the output.

Usage::

    python3 scripts/import_dune_exchange_outflows.py \\
        --ofac-csv ../dune/ofac_exchange_outflow.csv \\
        --ofac-summary ../dune/ofac_exchange_outflow_summary.json \\
        --ofac-meta ../dune/ofac_exchange_outflow.meta.json \\
        --cluster-csv ../dune/20261029_cluster_exchange_outflow.csv \\
        --cluster-summary ../dune/20261029_cluster_exchange_outflow_summary.json \\
        --cluster-execution 01M8E8P9Q0DZPSCZ0NN3PP4FZV
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
from pathlib import Path

from recon.observation import ROOT, json_file, utc_now, write_csv, write_json

FIELDS = (
    "cohort address token freeze_time_utc gross_1d_raw gross_7d_raw labeled_1d_raw labeled_7d_raw "
    "gross_1d_token gross_7d_token labeled_1d_token labeled_7d_token transfer_count"
).split()
RAW_FIELDS = ("gross_1d_raw", "gross_7d_raw", "labeled_1d_raw", "labeled_7d_raw")
TOKENS = ("USDT", "USDC")
WINDOWS = ("1d", "7d")
NIL_VALUES = {"", "<nil>", "NULL", "null", "\\N", "-"}
HOT_WALLET = "0x28c6c06298d514db089934071355e5743bf21d60"
HOT_WALLET_ENTITY = "Binance"
COHORT_LABELS = {
    "ofac_matched_starts": "OFAC 匹配的冻结起点（Ethereum USDT/USDC episode 起点）",
    "oct29_2026_cluster": "2026-10-29 多地址冻结集群（公开诱因未知）",
}
SCHEMA_VERSION = "dune_exchange_outflows.v1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raw_int(value: str | int | None) -> int:
    """Parse a raw token amount; Dune writes ``<nil>`` for an empty join."""
    text = str(value if value is not None else "").strip()
    if text in NIL_VALUES:
        return 0
    amount = int(text)
    if amount < 0:
        raise ValueError(f"negative token amount: {text}")
    return amount


def token_str(raw: int, decimals: int) -> str:
    return str(Decimal(raw) / (Decimal(10) ** decimals))


def share_str(labeled: int, gross: int) -> str | None:
    if gross <= 0:
        return None
    return str(Decimal(labeled) / Decimal(gross))


def _iso_utc(value: str) -> str:
    """Normalize ``2026-10-29 21:01:35`` (Dune, UTC) to ``2026-10-29T21:01:35Z``."""
    text = (value or "").strip()
    if not text:
        raise ValueError("missing freeze_time")
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T"))
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(timezone.utc).replace(tzinfo=None)
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_rows(path: Path, cohort: str, decimals: int = 6) -> list[dict]:
    """Read one raw Dune CSV export into canonical per-event rows."""
    if not path.is_file():
        raise ValueError(f"{path}: input CSV not found")
    rows: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"address", "token", "freeze_time", "transfer_count", *RAW_FIELDS}
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        for line_no, raw in enumerate(reader, start=2):
            token = (raw.get("token") or "").strip().upper()
            if token not in TOKENS:
                raise ValueError(f"{path}:{line_no}: unsupported token {token!r}")
            address = (raw.get("address") or "").strip().lower()
            if not address.startswith("0x") or len(address) != 42:
                raise ValueError(f"{path}:{line_no}: invalid address {address!r}")
            row = {
                "cohort": cohort,
                "address": address,
                "token": token,
                "freeze_time_utc": _iso_utc(raw.get("freeze_time", "")),
            }
            for field in RAW_FIELDS:
                row[field] = raw_int(raw.get(field))
                row[field.replace("_raw", "_token")] = token_str(row[field], decimals)
            row["transfer_count"] = raw_int(raw.get("transfer_count"))
            rows.append(row)
    if not rows:
        raise ValueError(f"{path}: no data rows")
    rows.sort(key=lambda r: (r["freeze_time_utc"], r["token"], r["address"]))
    return rows


def window_stats(rows: list[dict], window: str, decimals: int = 6) -> dict:
    gross = sum(r[f"gross_{window}_raw"] for r in rows)
    labeled = sum(r[f"labeled_{window}_raw"] for r in rows)
    return {
        "events": len(rows),
        "events_with_outflow": sum(1 for r in rows if r[f"gross_{window}_raw"] > 0),
        "events_with_labeled_outflow": sum(1 for r in rows if r[f"labeled_{window}_raw"] > 0),
        "gross_raw": str(gross),
        "gross_token": token_str(gross, decimals),
        "labeled_raw": str(labeled),
        "labeled_token": token_str(labeled, decimals),
        "labeled_share": share_str(labeled, gross),
    }


def summarize(rows: list[dict], cohort: str, decimals: int = 6) -> dict:
    by_token = {}
    for token in TOKENS:
        subset = [r for r in rows if r["token"] == token]
        if subset:
            by_token[token] = {"events": len(subset),
                               "windows": {w: window_stats(subset, w, decimals) for w in WINDOWS}}
    summary = {
        "label": COHORT_LABELS[cohort],
        "events": len(rows),
        "addresses": len({r["address"] for r in rows}),
        "tokens": {token: sum(1 for r in rows if r["token"] == token) for token in TOKENS},
        "windows": {w: window_stats(rows, w, decimals) for w in WINDOWS},
        "by_token": by_token,
    }
    frozen = {r["address"] for r in rows}
    if HOT_WALLET in frozen:
        rest = [r for r in rows if r["address"] != HOT_WALLET]
        summary["excluding_hot_wallet"] = {
            "address": HOT_WALLET,
            "entity": HOT_WALLET_ENTITY,
            "reason": "冻结地址本身是交易所热钱包；其冻结前转出属于交易所运营/归集，单独剔除后报告",
            "events": len(rest),
            "addresses": len({r["address"] for r in rest}),
            "windows": {w: window_stats(rest, w, decimals) for w in WINDOWS},
        }
    return summary


def _published_totals(published: dict) -> dict:
    """Return {field: raw} and share/rows entries from either Dune summary shape."""
    totals = published.get("totals", published)
    found = {}
    for field in RAW_FIELDS:
        entry = totals.get(field)
        if isinstance(entry, dict) and "raw" in entry:
            found[field] = raw_int(entry["raw"])
        elif entry is not None:
            found[field] = raw_int(entry)
    return found


def verify_published(rows: list[dict], published: dict, cohort: str) -> None:
    """Fail loudly when re-aggregating the rows no longer matches the Dune summary."""
    problems = []
    expected = _published_totals(published)
    for field, value in expected.items():
        actual = sum(r[field] for r in rows)
        if actual != value:
            problems.append(f"{field}: rows sum {actual} != published {value}")
    if "rows" in published and published["rows"] != len(rows):
        problems.append(f"rows: {len(rows)} != published {published['rows']}")
    for window in WINDOWS:
        share = published.get(f"labeled_share_{window}")
        if share is None:
            continue
        gross = sum(r[f"gross_{window}_raw"] for r in rows)
        labeled = sum(r[f"labeled_{window}_raw"] for r in rows)
        actual = share_str(labeled, gross)
        if actual is None or abs(Decimal(actual) - Decimal(str(share))) > Decimal("1e-12"):
            problems.append(f"labeled_share_{window}: {actual} != published {share}")
    exclusion = published.get("excluding_0x28c6")
    if exclusion and HOT_WALLET in {r["address"] for r in rows}:
        rest = [r for r in rows if r["address"] != HOT_WALLET]
        for field in RAW_FIELDS:
            entry = exclusion.get(field)
            if not isinstance(entry, dict) or "raw" not in entry:
                continue
            actual = sum(r[field] for r in rest)
            if actual != raw_int(entry["raw"]):
                problems.append(f"excluding_0x28c6.{field}: rows sum {actual} != published {entry['raw']}")
    if problems:
        raise ValueError(f"{cohort}: import does not reproduce the published Dune totals: " + "; ".join(problems))


def import_outflows(
    ofac_csv: Path,
    ofac_summary: Path,
    cluster_csv: Path,
    cluster_summary: Path,
    output: Path,
    *,
    decimals: int = 6,
    ofac_meta: Path | None = None,
    cluster_execution: str = "",
) -> dict:
    ofac_rows = normalize_rows(ofac_csv, "ofac_matched_starts", decimals)
    cluster_rows = normalize_rows(cluster_csv, "oct29_2026_cluster", decimals)
    ofac_published = json_file(ofac_summary)
    cluster_published = json_file(cluster_summary)
    verify_published(ofac_rows, ofac_published, "ofac_matched_starts")
    verify_published(cluster_rows, cluster_published, "oct29_2026_cluster")

    rows = ofac_rows + cluster_rows
    output.parent.mkdir(parents=True, exist_ok=True)
    write_csv(output, FIELDS, rows)
    meta = json_file(ofac_meta) if ofac_meta and ofac_meta.is_file() else {}
    summary = {
        "schema_version": SCHEMA_VERSION,
        "output": str(output),
        "output_sha256": sha256(output),
        "decimals": decimals,
        "cohorts": {
            "ofac_matched_starts": summarize(ofac_rows, "ofac_matched_starts", decimals),
            "oct29_2026_cluster": summarize(cluster_rows, "oct29_2026_cluster", decimals),
        },
        "hot_wallet": {
            "address": HOT_WALLET,
            "entity": HOT_WALLET_ENTITY,
            "note": "该地址在集群中自身被冻结两次（USDT/USDC）；其冻结前转出计为交易所运营流量",
        },
        "method": {
            "windows_days": [1, 7],
            "scope": "仅统计直接转出（tokens.transfers from=冻结地址）到标签对手方的金额；不含经中间地址/合约的间接路径",
            "label_rule": "cex.deposit_addresses 首次归集时间 < 冻结时间，或 cex.addresses 标签日期 < 冻结时间",
            "nil_rule": "Dune 导出中的 <nil> 表示窗口内无匹配转账，按 0 处理",
            "granularity": "block_time 只到秒，无法区分同一秒内转账与冻结的先后",
            "interpretation": "交易所热钱包的转出可能包含内部归集/运营动作，不解释为用户行为",
        },
        "inputs": {
            "ofac_csv": {"path": str(ofac_csv), "sha256": sha256(ofac_csv)},
            "cluster_csv": {"path": str(cluster_csv), "sha256": sha256(cluster_csv)},
            "ofac_summary": {"path": str(ofac_summary), "sha256": sha256(ofac_summary)},
            "cluster_summary": {"path": str(cluster_summary), "sha256": sha256(cluster_summary)},
        },
        "executions": {
            "ofac": meta.get("execution_id", ""),
            "ofac_sql_sha256": meta.get("sql_sha256", ""),
            "cluster": cluster_execution,
        },
        "generated_at_utc": utc_now(),
    }
    write_json(output.with_suffix(".summary.json"), summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ofac-csv", type=Path, required=True)
    parser.add_argument("--ofac-summary", type=Path, required=True)
    parser.add_argument("--ofac-meta", type=Path, default=None)
    parser.add_argument("--cluster-csv", type=Path, required=True)
    parser.add_argument("--cluster-summary", type=Path, required=True)
    parser.add_argument("--cluster-execution", default="")
    parser.add_argument("--decimals", type=int, default=6)
    parser.add_argument("--output", type=Path, default=ROOT / "data/observations/expansion/exchange_outflows.csv")
    args = parser.parse_args()
    summary = import_outflows(
        args.ofac_csv, args.ofac_summary, args.cluster_csv, args.cluster_summary, args.output,
        decimals=args.decimals, ofac_meta=args.ofac_meta, cluster_execution=args.cluster_execution,
    )
    for cohort, data in summary["cohorts"].items():
        w1, w7 = data["windows"]["1d"], data["windows"]["7d"]
        print(f"{cohort}: {data['events']} events / {data['addresses']} addresses; "
              f"1d gross {w1['gross_token']} labeled {w1['labeled_token']}; "
              f"7d gross {w7['gross_token']} labeled {w7['labeled_token']}")
    print(f"wrote {args.output} ({summary['output_sha256'][:12]}…)")


if __name__ == "__main__":
    main()
