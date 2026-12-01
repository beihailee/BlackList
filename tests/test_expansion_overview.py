"""Offline tests for the expansion overlay and the Dune outflow importer.

Every fixture is built inside a temporary directory, so these tests never depend
on the delivered ``data/`` tree and they exercise the degrade paths explicitly.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import expansion_overview
from expansion_overview import build, monthly_series
from import_dune_exchange_outflows import import_outflows, normalize_rows, share_str

ADDRESS_A = "0x" + "a1" * 20
ADDRESS_B = "0x" + "b2" * 20
ADDRESS_C = "0x" + "c3" * 20
ADDRESS_D = "0x" + "d4" * 20
ADDRESS_E = "0x" + "e5" * 20
EVENT_FIELDS = ("chain chain_id token contract event_type address block_number block_hash block_time_utc "
                "transaction_hash log_index topics data source_rpc host").split()
CUTOFF_FIELDS = ("chain chain_id token address balance_block balance_time_utc balance_raw balance_token "
                 "status missing_reason").split()
LABEL_FIELDS = ("chain address entity label_date label_date_basis wallet_type source_name source_url "
                "snapshot_sha256").split()
OUTFLOW_FIELDS = ("cohort address token freeze_time_utc gross_1d_raw gross_7d_raw labeled_1d_raw labeled_7d_raw "
                  "gross_1d_token gross_7d_token labeled_1d_token labeled_7d_token transfer_count").split()
DUNE_FIELDS = ("address token freeze_time gross_1d_raw gross_7d_raw labeled_1d_raw labeled_7d_raw "
               "transfer_count").split()
LABEL_SNAPSHOT = "1" * 64


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_json(path: Path, payload: dict) -> Path:
    return write_text(path, json.dumps(payload, indent=2, sort_keys=True))


def event_row(address: str, event_type: str, block: int, time_utc: str) -> dict:
    return {
        "chain": "base", "chain_id": 8453, "token": "USDC", "contract": "0x" + "f" * 40,
        "event_type": event_type, "address": address, "block_number": block,
        "block_hash": "0x" + "1" * 64, "block_time_utc": time_utc,
        "transaction_hash": "0x" + f"{block:064x}", "log_index": 0,
        "topics": "[]", "data": "0x", "source_rpc": "fixture", "host": "fixture",
    }


def fixture_root(temp: Path, *, with_ethereum: bool = False, declare_integrity: bool = True,
                 with_tron: bool = True, tron_reference: tuple[int, int] = (3, 1)) -> Path:
    """Minimal but realistic expansion tree: Base with cutoff, Arbitrum events only."""
    root = temp
    write_json(root / "config/chains.json", {
        "base": {"chain": "base", "chain_id": 8453, "token": "USDC", "decimals": 6, "contract": "0x" + "f" * 40},
        "arbitrum": {"chain": "arbitrum", "chain_id": 42161, "token": "USDC", "decimals": 6, "contract": "0x" + "e" * 40},
    })

    base_events = write_csv(root / "data/observations/base/events.csv", EVENT_FIELDS, [
        event_row(ADDRESS_A, "freezing", 10, "2024-01-05T00:00:00Z"),
        event_row(ADDRESS_B, "freezing", 20, "2024-01-20T00:00:00Z"),
        event_row(ADDRESS_C, "freezing", 21, "2024-01-05T06:00:00Z"),
        event_row(ADDRESS_A, "unfreezing", 30, "2024-03-05T00:00:00Z"),
    ])
    write_json(root / "data/observations/base/summary.json", {
        "chain": "base", "chain_id": 8453, "token": "USDC", "contract": "0x" + "f" * 40,
        "event_counts": {"freezing": 3, "unfreezing": 1}, "events": 4, "unique_addresses": 3,
        "first_block": 10, "last_block": 30,
        "first_time_utc": "2024-01-05T00:00:00Z", "last_time_utc": "2024-03-05T00:00:00Z",
    })
    write_json(root / "data/observations/base/manifest.json", {"events_sha256": sha256(base_events)})

    balances = write_csv(root / "data/observations/base/cutoff_balances.csv", CUTOFF_FIELDS, [
        dict(chain="base", chain_id=8453, token="USDC", address=ADDRESS_A, balance_block=52011726,
             balance_time_utc="2026-09-30T23:59:59Z", balance_raw="12500000", balance_token="12.5",
             status="complete", missing_reason=""),
        dict(chain="base", chain_id=8453, token="USDC", address=ADDRESS_B, balance_block=52011726,
             balance_time_utc="2026-09-30T23:59:59Z", balance_raw="0", balance_token="0",
             status="complete", missing_reason=""),
        dict(chain="base", chain_id=8453, token="USDC", address=ADDRESS_C, balance_block=52011726,
             balance_time_utc="2026-09-30T23:59:59Z", balance_raw="0", balance_token="0",
             status="complete", missing_reason=""),
    ])
    write_json(root / "data/observations/base/cutoff_balances_summary.json", {
        "chain": "base", "chain_id": 8453, "token": "USDC", "addresses": 3, "complete": 3,
        "zero_balance": 2, "unavailable": 0, "cutoff": "2026-10-01T00:00:00Z",
        "cutoff_block": 52011726, "cutoff_block_time_utc": "2026-09-30T23:59:59Z", "total_token": "12.500000",
        "events_sha256": sha256(base_events) if declare_integrity else "0" * 64,
        "balances_sha256": sha256(balances),
    })

    arbitrum_events = write_csv(root / "data/observations/arbitrum/events.csv", EVENT_FIELDS, [
        dict(event_row(ADDRESS_D, "freezing", 100, "2024-02-10T00:00:00Z"), chain="arbitrum", chain_id=42161,
             contract="0x" + "e" * 40),
    ])
    write_json(root / "data/observations/arbitrum/summary.json", {
        "chain": "arbitrum", "chain_id": 42161, "token": "USDC", "contract": "0x" + "e" * 40,
        "event_counts": {"freezing": 1, "unfreezing": 0}, "events": 1, "unique_addresses": 1,
        "first_block": 100, "last_block": 100,
        "first_time_utc": "2024-02-10T00:00:00Z", "last_time_utc": "2024-02-10T00:00:00Z",
    })
    write_json(root / "data/observations/arbitrum/manifest.json", {"events_sha256": sha256(arbitrum_events)})

    labels = write_csv(root / "data/raw/exchange_labels/exchange_labels.csv", LABEL_FIELDS, [
        dict(chain="base", address=ADDRESS_A, entity="Binance", label_date="2024-01-01",
             label_date_basis="added_date", wallet_type="hot", source_name="fixture",
             source_url="https://example.org", snapshot_sha256=LABEL_SNAPSHOT),
        dict(chain="base", address=ADDRESS_B, entity="OKX", label_date="2024-01-10",
             label_date_basis="added_date", wallet_type="hot", source_name="fixture",
             source_url="https://example.org", snapshot_sha256=LABEL_SNAPSHOT),
        dict(chain="base", address=ADDRESS_C, entity="Kraken", label_date="2024-01-05",
             label_date_basis="added_date", wallet_type="hot", source_name="fixture",
             source_url="https://example.org", snapshot_sha256=LABEL_SNAPSHOT),
        dict(chain="arbitrum", address=ADDRESS_D, entity="Binance", label_date="",
             label_date_basis="", wallet_type="hot", source_name="fixture",
             source_url="https://example.org", snapshot_sha256=LABEL_SNAPSHOT),
    ])
    write_json(root / "data/raw/exchange_labels/exchange_labels.summary.json", {
        "labels": 4, "dated_labels": 3, "undated_labels": 1,
        "by_chain": {"base": 3, "arbitrum": 1}, "output_sha256": sha256(labels),
        "generated_at_utc": "2026-11-27T10:22:32+00:00",
    })

    outflow_rows = [
        dict(cohort="ofac_matched_starts", address=ADDRESS_A, token="USDT",
             freeze_time_utc="2023-10-19T20:37:35Z", gross_1d_raw=0, gross_7d_raw=103966679,
             labeled_1d_raw=0, labeled_7d_raw=0, gross_1d_token="0", gross_7d_token="103.966679",
             labeled_1d_token="0", labeled_7d_token="0", transfer_count=1),
        dict(cohort="oct29_2026_cluster", address=ADDRESS_B, token="USDT",
             freeze_time_utc="2026-10-29T21:01:35Z", gross_1d_raw=500000000000, gross_7d_raw=500000000000,
             labeled_1d_raw=100000000000, labeled_7d_raw=100000000000, gross_1d_token="500000",
             gross_7d_token="500000", labeled_1d_token="100000", labeled_7d_token="100000", transfer_count=11),
    ]
    outflows_csv = write_csv(root / "data/observations/expansion/exchange_outflows.csv",
                             OUTFLOW_FIELDS, outflow_rows)
    write_json(root / "data/observations/expansion/exchange_outflows.summary.json", {
        "schema_version": "dune_exchange_outflows.v1",
        "decimals": 6,
        "output_sha256": sha256(outflows_csv),
        "generated_at_utc": "2026-11-27T11:00:00+00:00",
        "cohorts": {
            "ofac_matched_starts": {"events": 1, "addresses": 1, "tokens": {"USDT": 1},
                                    "windows": {"1d": {"labeled_share": None}, "7d": {"labeled_share": "0"}}},
            "oct29_2026_cluster": {"events": 1, "addresses": 1, "tokens": {"USDT": 1},
                                   "windows": {"1d": {"labeled_share": "0.2"}, "7d": {"labeled_share": "0.2"}}},
        },
        "executions": {"ofac": "01TESTOFAC", "cluster": "01TESTCLUSTER"},
        "method": {"scope": "direct transfers only"},
    })

    write_json(root / "data/observations/expansion/second_source/comparison.json", {
        "schema_version": "evm_second_source.v1",
        "generated_at_utc": "2026-11-27T12:40:00+00:00",
        "chains": {
            "arbitrum": {
                "provider": "Etherscan API V2 (chainid 42161)",
                "primary": {"path": "data/observations/arbitrum/events.csv", "sha256": "a" * 64, "events": 1},
                "second": {"path": "data/observations/expansion/second_source/arbitrum-etherscan/events.csv",
                           "sha256": "b" * 64, "events": 1},
                "agreement": {"mode": "full", "primary_events": 1, "second_events": 1, "matched": 1,
                              "missing_in_second": 0, "field_mismatch_keys": 0, "field_mismatch_rows": 0,
                              "extra_in_second": 0, "identical": True},
            },
            "base": {
                "provider": "https://base.gateway.tenderly.co",
                "agreement": {"mode": "stratified_sample", "primary_events": 4, "sampled": 2, "matched": 2,
                              "missing_in_second": 0, "field_mismatch_keys": 0, "identical": True},
                "limitations": "免费 RPC 的 eth_getLogs 区间上限使全量重扫不现实，Base 采用分层抽样",
            },
        },
    })

    write_json(root / "data/observations/expansion/tracker_coverage.json", {
        "schema_version": "tracker_coverage.v1",
        "generated_at_utc": "2026-11-27T12:45:00+00:00",
        "window": {"start_utc": "2024-01-01T00:00:00Z", "end_exclusive_utc": "2026-10-01T00:00:00Z"},
        "tracker": {"source": "tronscan_blacklist",
                    "path": "data/observations/trackers/tronscan_blacklist_20261127T124500Z.json",
                    "sha256": "c" * 64, "rows": 100, "total_reported": 100, "page_size": 100,
                    "retrieved_at_utc": "2026-11-27T12:45:00Z", "by_token": {"USDT": 100}},
        "ours": {"path": "data/observations/tron-aligned/events.csv", "sha256": "d" * 64,
                 "freezing": 3, "unfreezing": 1},
        "coverage": {"ours_freezing": 3, "ours_unfreezing": 1, "freezing_matched_in_tracker": 2,
                     "freezing_missing_in_tracker": 1, "freezing_coverage_pct": 66.67,
                     "unfreezing_matched_in_tracker": 0, "tracker_rows_in_window": 3,
                     "tracker_rows_in_window_matched_ours": 2, "tracker_rows_in_window_unmatched": 1,
                     "tracker_unmatched_share_pct": 33.33, "duplicate_transaction_hashes": 0,
                     "duplicate_extra_rows": 0,
                     "by_year": {"2024": {"ours": 3, "matched": 2, "coverage_pct": 66.67}}},
        "evidence": {"rows": 2, "csv": "data/observations/expansion/tracker_coverage_evidence.csv"},
    })

    write_json(root / "data/observations/expansion/sanctions_multi_list.json", {
        "schema_version": "sanctions_multi_list.v1",
        "generated_at_utc": "2026-11-27T12:50:00+00:00",
        "source": {"url": "https://data.opensanctions.org/datasets/latest/sanctions/entities.ftm.json",
                   "retrieved_at_utc": "2026-11-27T12:47:42Z", "raw_sha256": "e" * 64,
                   "csv": "data/raw/sanctions/sanctions_crypto_wallets.csv", "csv_sha256": "f" * 64,
                   "wallets": 100, "evm_wallets": 10, "tron_wallets": 90,
                   "by_dataset": {"us_ofac_sdn": 50, "il_mod_crypto": 40}},
        "chains": {
            "ethereum": {"addresses": 1000, "matched_any": 5, "matched_ofac": 4,
                         "matched_only_other_lists": 1, "matched_share_pct": 0.5,
                         "by_list": {"us_ofac_sdn": 4, "il_mod_crypto": 1}},
            "tron": {"addresses": 2000, "matched_any": 60, "matched_ofac": 20,
                     "matched_only_other_lists": 40, "matched_share_pct": 3.0,
                     "by_list": {"us_ofac_sdn": 20, "il_mod_crypto": 40}},
        },
        "matches": 65,
        "evidence": {"csv": "data/observations/expansion/sanctions_multi_list_matches.csv"},
    })

    HOT_WALLET = "0x28c6c06298d514db089934071355e5743bf21d60"
    entity_rows = [
        {"row_kind": "entity", "cohort": "oct29_2026_cluster", "subject": ADDRESS_A, "token": "USDT",
         "freeze_time": "2026-10-29 21:01:35", "label_type": "deposit", "cex_name": "Kraken",
         "labeled_tx_count": "3", "first_labeled_block_time": "", "last_labeled_block_time": "",
         "distinct_labeled_counterparties": "1", "labeled_1d_raw": "100000000", "labeled_7d_raw": "200000000",
         "labeled_30d_raw": "300000000", "labeled_prior30d_raw": "100000000",
         "gross_30d_raw": "", "gross_prior30d_raw": ""},
        {"row_kind": "entity", "cohort": "oct29_2026_cluster", "subject": HOT_WALLET, "token": "USDT",
         "freeze_time": "2026-10-29 21:02:47", "label_type": "hot", "cex_name": "Binance",
         "labeled_tx_count": "2", "first_labeled_block_time": "", "last_labeled_block_time": "",
         "distinct_labeled_counterparties": "1", "labeled_1d_raw": "0", "labeled_7d_raw": "0",
         "labeled_30d_raw": "100000000", "labeled_prior30d_raw": "200000000",
         "gross_30d_raw": "", "gross_prior30d_raw": ""},
        {"row_kind": "total", "cohort": "oct29_2026_cluster", "subject": ADDRESS_A, "token": "USDT",
         "freeze_time": "", "label_type": "", "cex_name": "", "labeled_tx_count": "",
         "first_labeled_block_time": "", "last_labeled_block_time": "",
         "distinct_labeled_counterparties": "", "labeled_1d_raw": "", "labeled_7d_raw": "",
         "labeled_30d_raw": "", "labeled_prior30d_raw": "",
         "gross_30d_raw": "1000000000", "gross_prior30d_raw": "1000000000"},
        {"row_kind": "total", "cohort": "oct29_2026_cluster", "subject": HOT_WALLET, "token": "USDT",
         "freeze_time": "", "label_type": "", "cex_name": "", "labeled_tx_count": "",
         "first_labeled_block_time": "", "last_labeled_block_time": "",
         "distinct_labeled_counterparties": "", "labeled_1d_raw": "", "labeled_7d_raw": "",
         "labeled_30d_raw": "", "labeled_prior30d_raw": "",
         "gross_30d_raw": "1000000000", "gross_prior30d_raw": "1000000000"},
        {"row_kind": "total", "cohort": "ofac_matched_starts", "subject": ADDRESS_C, "token": "USDT",
         "freeze_time": "", "label_type": "", "cex_name": "", "labeled_tx_count": "",
         "first_labeled_block_time": "", "last_labeled_block_time": "",
         "distinct_labeled_counterparties": "", "labeled_1d_raw": "", "labeled_7d_raw": "",
         "labeled_30d_raw": "", "labeled_prior30d_raw": "",
         "gross_30d_raw": "500000000", "gross_prior30d_raw": "0"},
    ]
    with (root / "data/observations/expansion/exchange_outflow_entities.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(entity_rows[0]))
        writer.writeheader()
        writer.writerows(entity_rows)

    daily_rows = [
        {"row_kind": "total", "cohort": "oct29_2026_cluster", "subject": ADDRESS_A, "day_offset": "-1",
         "cex_name": "<nil>", "label_type": "<nil>", "tx": "2", "amount_raw": "<nil>", "gross_raw": "1000000000"},
        {"row_kind": "entity", "cohort": "oct29_2026_cluster", "subject": ADDRESS_A, "day_offset": "-1",
         "cex_name": "Kraken", "label_type": "deposit", "tx": "1", "amount_raw": "400000000", "gross_raw": "<nil>"},
        {"row_kind": "total", "cohort": "oct29_2026_cluster", "subject": HOT_WALLET, "day_offset": "-1",
         "cex_name": "<nil>", "label_type": "<nil>", "tx": "1", "amount_raw": "<nil>", "gross_raw": "500000000"},
        {"row_kind": "entity", "cohort": "oct29_2026_cluster", "subject": HOT_WALLET, "day_offset": "-1",
         "cex_name": "Binance", "label_type": "hot", "tx": "1", "amount_raw": "500000000", "gross_raw": "<nil>"},
    ]
    with (root / "data/observations/expansion/exchange_daily_series.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(daily_rows[0]))
        writer.writeheader()
        writer.writerows(daily_rows)

    deposit_rows = [
        {"scope": "frozen_address", "blockchain": "ethereum", "address": ADDRESS_A, "cex_name": "Kraken",
         "label_time": "2023-01-01 00:00:00.000 UTC"},
        {"scope": "seed_counterparty", "blockchain": "ethereum", "address": ADDRESS_C, "cex_name": "Binance",
         "label_time": "2023-06-01 00:00:00.000 UTC"},
    ]
    with (root / "data/observations/expansion/deposit_labels.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(deposit_rows[0]))
        writer.writeheader()
        writer.writerows(deposit_rows)

    pu_rows = [
        {"cohort": "van_loon_2025", "address": ADDRESS_A, "token": "USDT",
         "unfreeze_time": "2025-03-22 10:00:00", "tx_after": "3", "recipients_after": "2",
         "gross_after_raw": "200000000", "gross_before_raw": "0", "labeled_after_raw": "200000000",
         "labeled_before_raw": "0", "deposit_after_raw": "0", "hot_after_raw": "200000000",
         "first_outflow_time": "2025-03-22 12:00:00.000 UTC"},
        {"cohort": "other", "address": ADDRESS_B, "token": "USDC",
         "unfreeze_time": "2024-11-20 15:51:47", "tx_after": "1", "recipients_after": "1",
         "gross_after_raw": "0", "gross_before_raw": "100000000", "labeled_after_raw": "0",
         "labeled_before_raw": "50000000", "deposit_after_raw": "0", "hot_after_raw": "0",
         "first_outflow_time": ""},
    ]
    with (root / "data/observations/expansion/post_unfreeze_outflows.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(pu_rows[0]))
        writer.writeheader()
        writer.writerows(pu_rows)

    l2_rows = [
        {"row_kind": "total", "chain": "base", "address": ADDRESS_A, "cex_name": "<nil>", "label_type": "<nil>",
         "tx": "<nil>", "distinct_counterparties": "<nil>", "labeled_30d_raw": "<nil>", "gross_30d_raw": "1000000000"},
        {"row_kind": "entity", "chain": "base", "address": ADDRESS_A, "cex_name": "Coinbase", "label_type": "deposit",
         "tx": "2", "distinct_counterparties": "1", "labeled_30d_raw": "400000000", "gross_30d_raw": "<nil>"},
    ]
    with (root / "data/observations/expansion/l2_prefreeze_outflows.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(l2_rows[0]))
        writer.writeheader()
        writer.writerows(l2_rows)

    write_json(root / "data/observations/expansion/wallet_graph.json", {
        "schema_version": "wallet_graph.v1",
        "generated_at_utc": "2026-11-27T13:08:00+00:00",
        "decimals": 6,
        "window": "冻结前 7 天（每个种子独立窗口）",
        "excluded_seeds": ["0x28c6c06298d514db089934071355e5743bf21d60"],
        "seeds": {"total": 2, "ofac_matched_starts": 1, "oct29_2026_cluster": 1},
        "shared_counterparties": 2,
        "totals": {"clusters": 1, "clustered_seeds": 2, "unclustered_seeds": 0,
                   "clusters_with_entity": 1, "captioned_seeds": 2, "mean_entity_purity": 1.0},
        "clusters": [{
            "members": 2, "cohorts": {"ofac_matched_starts": 1, "oct29_2026_cluster": 1},
            "shared_counterparties": 2, "labelled_shared_counterparties": 1,
            "top_counterparties": [{"address": "0x" + "b" * 40, "seeds": 2, "label": "Binance",
                                    "amount_token": "100"}],
            "dominant_entity": "Lazarus Group", "entity_purity": 1.0, "captioned_members": 2,
            "entities": {"Lazarus Group": 2},
            "member_addresses": [ADDRESS_A, ADDRESS_B],
        }],
        "source": {"edges_csv": "data/observations/expansion/wallet_graph_shared_counterparties.csv",
                   "sha256": "c" * 64, "query": "docs/dune-sql/wallet_graph_shared_counterparties.sql",
                   "execution_id": "01M8EHV2QAY3JGDT5V8WNPKFS0",
                   "labels": "data/raw/exchange_labels/exchange_labels.csv",
                   "entities": "data/raw/sanctions/sanctions_crypto_wallets.csv"},
    })

    write_json(root / "data/observations/expansion/outflow_window_sensitivity.json", {
        "schema_version": "outflow_window_sensitivity.v1",
        "generated_at_utc": "2026-11-27T13:01:00+00:00",
        "decimals": 6,
        "windows": ["6h", "1d", "7d"],
        "cohorts": {
            "ofac_matched_starts": {
                "events": 2,
                "tokens": ["USDC", "USDT"],
                "by_window": {
                    "6h": {"events": 2, "events_with_outflow": 0, "gross_raw": "0", "gross_token": "0",
                           "labeled_raw": "0", "labeled_token": "0", "labeled_share": None},
                    "1d": {"events": 2, "events_with_outflow": 0, "gross_raw": "0", "gross_token": "0",
                           "labeled_raw": "0", "labeled_token": "0", "labeled_share": None},
                    "7d": {"events": 2, "events_with_outflow": 1, "gross_raw": "103966679",
                           "gross_token": "103.966679", "labeled_raw": "0", "labeled_token": "0",
                           "labeled_share": "0"},
                },
            },
            "oct29_2026_cluster": {
                "events": 2,
                "tokens": ["USDT"],
                "by_window": {
                    "6h": {"events": 2, "events_with_outflow": 1, "gross_raw": "500000000000",
                           "gross_token": "500000", "labeled_raw": "50000000000", "labeled_token": "50000",
                           "labeled_share": "0.1"},
                    "1d": {"events": 2, "events_with_outflow": 1, "gross_raw": "500000000000",
                           "gross_token": "500000", "labeled_raw": "50000000000", "labeled_token": "50000",
                           "labeled_share": "0.1"},
                    "7d": {"events": 2, "events_with_outflow": 1, "gross_raw": "500000000000",
                           "gross_token": "500000", "labeled_raw": "50000000000", "labeled_token": "50000",
                           "labeled_share": "0.1"},
                },
                "excluding_hot_wallet": {
                    "address": "0x28c6c06298d514db089934071355e5743bf21d60",
                    "events": 1,
                    "by_window": {
                        "6h": {"events": 1, "events_with_outflow": 1, "gross_raw": "100000000000",
                               "gross_token": "100000", "labeled_raw": "1000000000", "labeled_token": "1000",
                               "labeled_share": "0.01"},
                        "1d": {"events": 1, "events_with_outflow": 1, "gross_raw": "100000000000",
                               "gross_token": "100000", "labeled_raw": "1000000000", "labeled_token": "1000",
                               "labeled_share": "0.01"},
                        "7d": {"events": 1, "events_with_outflow": 1, "gross_raw": "100000000000",
                               "gross_token": "100000", "labeled_raw": "1000000000", "labeled_token": "1000",
                               "labeled_share": "0.01"},
                    },
                },
            },
        },
        "source": {"path": "data/observations/expansion/outflow_window_sensitivity.csv", "sha256": "a" * 64,
                   "query": "docs/dune-sql/outflow_window_sensitivity.sql", "sql_sha256": "b" * 64,
                   "execution_id": "01M8EHE2SXC2P83WSDYQG2HQ34"},
    })

    write_json(root / "data/observations/expansion/court_dockets.json", {
        "schema_version": "court_dockets.v1",
        "generated_at_utc": "2026-11-27T12:58:00+00:00",
        "source": {"api": "https://www.courtlistener.com/api/rest/v4",
                   "storage": "https://storage.courtlistener.com/",
                   "queries": {"stablecoin_forfeiture": '"stablecoin" AND "forfeiture"'},
                   "query_counts": {"stablecoin_forfeiture": 418},
                   "rate_limit": "free tier 5 requests/minute, 125/day; responses cached on disk"},
        "dockets": [{
            "docket_id": 68826717,
            "case_name": "United States v. 1,168,679 In Funds",
            "docket_number": "2:24-cv-04640",
            "court": "District Court, C.D. California",
            "date_filed": "2024-06-04",
            "query": "stablecoin_forfeiture",
            "documents_total": 1,
            "documents_available": 1,
            "addresses_found": 2,
            "matched_addresses": 1,
            "documents": [{"id": 1, "description": "Complaint", "filepath_local": "recap/gov.uscourts.cacd.1.pdf",
                           "is_available": True, "page_count": 10, "document_number": 1,
                           "sha256": "a" * 64, "addresses": [ADDRESS_A, ADDRESS_B]}],
        }],
        "totals": {"dockets": 1, "documents_total": 1, "documents_available": 1,
                   "documents_scanned": 1, "unique_addresses": 2, "addresses_in_our_tables": 1,
                   "match_rows": 1, "cases_with_matches": 1},
        "addresses": [{"address": ADDRESS_A, "chain_hint": "evm", "documents": ["68826717", "1"]}],
    })

    write_json(root / "data/observations/trackers/manifest.json", {
        "snapshots": [{
            "source": "blocksec_usdc", "source_name": "BlockSec USDC Freeze Tracker",
            "retrieved_at_utc": "2026-11-27T09:37:51+00:00", "url": "https://example.org/tracker",
            "raw_sha256": "2" * 64,
            "summary": {"rows": 100, "by_chain_id": {"8453": 17, "42161": 8},
                        "by_event_type": {"freeze": 97, "unfreeze": 3}},
        }],
    })

    if with_tron:
        tron_events = [
            ("freezing", 1704412800000, "2024-01-05T00:00:00Z"),
            ("freezing", 1707523200000, "2024-02-10T00:00:00Z"),
            ("freezing", 1708387200000, "2024-02-20T00:00:00Z"),
            ("unfreezing", 1708819200000, "2024-02-25T00:00:00Z"),
        ]
        write_csv(root / "data/observations/tron-aligned/events.csv",
                  ("chain token event_type transaction_hash log_index block_number timestamp_ms address contract").split(),
                  [dict(chain="tron", token="USDT", event_type=kind, transaction_hash=f"{index:064x}",
                        log_index=1, block_number=100 + index, timestamp_ms=stamp,
                        address=ADDRESS_A if index % 2 else ADDRESS_B,
                        contract="TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t")
                   for index, (kind, stamp, _) in enumerate(tron_events)])
        write_csv(root / "data/observations/tron-aligned/receipt_sample.csv",
                  ("chain token event_type transaction_hash log_index block_number timestamp_ms address contract status").split(),
                  [dict(chain="tron", token="USDT", event_type="freezing", transaction_hash="0" * 64, log_index=1,
                        block_number=100, timestamp_ms=1704412800000, address=ADDRESS_A,
                        contract="TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", status="match")])
        write_json(root / "data/observations/tron-aligned/summary.json", {
            "chain": "tron", "token": "USDT", "source_host": "api.trongrid.io",
            "start_ms": 1704067200000, "requested_end_exclusive_ms": 1790812800000,
            "covered_end_exclusive_ms": 1790812800000, "complete_requested_window": True,
            "event_count": 4, "event_counts": {"freezing": 3, "unfreezing": 1},
            "first_event_block": 100, "last_event_block": 200,
            "receipt_checks": {"match": 1}, "error": None,
        })
        write_json(root / "config/aligned_study_reference.json", {
            "schema_version": "aligned_study_reference.v1",
            "source": {"path": "docs/aligned-study.md", "section": "结果与覆盖"},
            "tron_usdt": {"freezing": tron_reference[0], "unfreezing": tron_reference[1]},
        })

    if with_ethereum:
        write_json(root / "data/observations/ethereum-study/ethereum-logs.json", [
            {"address": ADDRESS_E, "block_time_utc": "2024-02-01T00:00:00Z", "event_type": "freezing"},
        ])
        with (root / "data/raw/exchange_labels/exchange_labels.csv").open("a", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerow(["ethereum", ADDRESS_E, "Coinbase", "2024-01-01", "added_date",
                                         "hot", "fixture", "https://example.org", LABEL_SNAPSHOT])
    return root


class MonthlySeriesTest(unittest.TestCase):
    def test_gap_months_are_filled_with_zeros(self):
        events = [
            event_row(ADDRESS_A, "freezing", 10, "2024-01-05T00:00:00Z"),
            event_row(ADDRESS_A, "unfreezing", 20, "2024-03-05T00:00:00Z"),
        ]
        series = monthly_series(events)
        self.assertEqual([row["month"] for row in series], ["2024-01", "2024-02", "2024-03"])
        self.assertEqual(series[0]["freezing"], 1)
        self.assertEqual(series[1], {"month": "2024-02", "freezing": 0, "unfreezing": 0, "addresses": 0})
        self.assertEqual(series[2]["unfreezing"], 1)

    def test_events_without_timestamps_are_skipped(self):
        self.assertEqual(monthly_series([event_row(ADDRESS_A, "freezing", 1, "")]), [])


class ExpansionOverlayTest(unittest.TestCase):
    def build(self, **kwargs):
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td), **kwargs)
            return build(root, use_cache=False)

    def test_chain_events_and_cutoff_are_wired_through(self):
        payload = self.build()
        base = payload["chains"]["base"]
        self.assertEqual((base["events"], base["freezing"], base["unfreezing"]), (4, 3, 1))
        self.assertEqual(base["integrity"]["events_sha256_match"], True)
        self.assertEqual(base["integrity"]["balances_sha256_match"], True)
        cutoff = base["cutoff"]
        self.assertEqual(cutoff["addresses"], 3)
        self.assertEqual(cutoff["zero_balance"], 2)
        self.assertEqual(cutoff["nonzero"], 1)
        self.assertEqual(cutoff["total_token"], "12.500000")
        self.assertTrue(cutoff["total_matches_rows"])
        self.assertEqual(cutoff["top_addresses"], [{"address": ADDRESS_A, "balance_token": "12.5"}])
        self.assertEqual(payload["totals"]["events"], 5)
        self.assertEqual(payload["totals"]["cutoff_addresses"], 3)

    def test_missing_cutoff_degrades_to_null_with_warning(self):
        payload = self.build()
        self.assertIsNone(payload["chains"]["arbitrum"]["cutoff"])
        self.assertIn("arbitrum: 未找到截止余额 artifacts，截止区块留空", payload["warnings"])

    def test_label_overlap_requires_strictly_earlier_label_date(self):
        payload = self.build()
        overlap = payload["exchange_labels"]["overlap"]["base"]
        self.assertEqual(overlap, {"status": "computed", "checked_events": 3,
                                   "freezing_events": 2, "addresses": 2})
        labels = payload["exchange_labels"]
        self.assertEqual((labels["labels"], labels["dated_labels"], labels["undated_labels"]), (4, 3, 1))
        self.assertEqual(labels["unique_addresses"], 4)
        self.assertEqual(labels["entities"][0]["entity"], "Binance")
        self.assertTrue(labels["source"]["sha256_matches"])

    def test_ethereum_overlap_is_computed_when_logs_are_present(self):
        payload = self.build(with_ethereum=True)
        self.assertEqual(payload["exchange_labels"]["overlap"]["ethereum"],
                         {"status": "computed", "checked_events": 1, "freezing_events": 1, "addresses": 1})
        self.assertNotIn("exchange labels: Ethereum 事件缺失，标签重叠只在 Base/Arbitrum 上计算", payload["warnings"])

    def test_declared_digest_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td), declare_integrity=False)
            payload = build(root, use_cache=False)
        base = payload["chains"]["base"]
        self.assertFalse(base["integrity"]["events_sha256_match"])
        self.assertTrue(any("sha256 与声明值不一致" in warning for warning in payload["warnings"]))

    def test_outflows_and_tracker_snapshot_are_exposed(self):
        payload = self.build()
        outflows = payload["outflows"]
        self.assertEqual(outflows["executions"]["ofac"], "01TESTOFAC")
        self.assertEqual(outflows["top_events"]["oct29_2026_cluster"][0]["address"], ADDRESS_B)
        self.assertEqual(outflows["top_events"]["ofac_matched_starts"][0]["gross_7d_token"], "103.966679")
        self.assertTrue(outflows["source"]["csv_sha256_matches"])
        tracker = payload["tracker_cross_check"][0]
        self.assertEqual(tracker["by_chain_id"]["8453"], 17)

    def test_empty_tree_degrades_without_raising(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(Path(td), use_cache=False)
        self.assertEqual(payload["schema_version"], expansion_overview.SCHEMA_VERSION)
        self.assertEqual(payload["chains"]["base"]["events"], 0)
        self.assertIsNone(payload["chains"]["base"]["cutoff"])
        self.assertIsNone(payload["exchange_labels"])
        self.assertIsNone(payload["outflows"])
        self.assertTrue(any("exchange labels: 未找到 canonical 标签表" in w for w in payload["warnings"]))
        self.assertTrue(any("outflows: 未找到 canonical 摘要" in w for w in payload["warnings"]))

    def test_cache_invalidates_when_a_watched_file_changes(self):
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            first = build(root)
            self.assertIs(build(root), first)
            with (root / "data/observations/base/summary.json").open("a", encoding="utf-8") as stream:
                stream.write("\n")
            self.assertIsNot(build(root), first)


class TronCrosscheckTest(unittest.TestCase):
    def test_refetch_is_compared_with_the_documented_baseline(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        tron = payload["tron_crosscheck"]
        self.assertEqual((tron["events"], tron["freezing"], tron["unfreezing"]), (4, 3, 1))
        self.assertEqual(tron["window"]["start_utc"], "2024-01-01T00:00:00Z")
        self.assertEqual(tron["window"]["end_exclusive_utc"], "2026-10-01T00:00:00Z")
        self.assertTrue(tron["coverage"]["complete_requested_window"])
        self.assertEqual(tron["receipt_checks"], {"match": 1})
        self.assertEqual([row["month"] for row in tron["monthly"]], ["2024-01", "2024-02"])
        self.assertEqual(tron["monthly"][1]["freezing"], 2)
        self.assertEqual(tron["monthly"][1]["unfreezing"], 1)
        self.assertTrue(tron["comparison"]["match"])
        self.assertEqual(tron["comparison"]["fields"]["freezing"],
                         {"expected": 3, "actual": 3, "delta": 0, "match": True})
        self.assertEqual(len(tron["source"]["sha256"]), 64)

    def test_baseline_mismatch_is_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td), tron_reference=(4, 1)), use_cache=False)
        tron = payload["tron_crosscheck"]
        self.assertFalse(tron["comparison"]["match"])
        self.assertEqual(tron["comparison"]["fields"]["freezing"]["delta"], -1)
        self.assertTrue(any("重取计数与文档基准不一致" in warning for warning in payload["warnings"]))

    def test_missing_refetch_degrades_to_null(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td), with_tron=False), use_cache=False)
        self.assertIsNone(payload["tron_crosscheck"])
        self.assertTrue(any("tron: 未找到 TronGrid 同窗重取结果" in warning for warning in payload["warnings"]))


class SecondSourceTest(unittest.TestCase):
    def test_second_source_block_reads_full_and_sampled_checks(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        block = payload["second_source"]
        self.assertTrue(block["all_identical"])
        arbitrum = block["chains"]["arbitrum"]
        self.assertEqual((arbitrum["mode"], arbitrum["matched"], arbitrum["second_events"]), ("full", 1, 1))
        base = block["chains"]["base"]
        self.assertEqual((base["mode"], base["sampled"], base["identical"]), ("stratified_sample", 2, True))
        self.assertIn("分层抽样", base["limitations"])
        self.assertEqual(len(block["source"]["sha256"]), 64)

    def test_second_source_mismatch_is_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            path = root / "data/observations/expansion/second_source/comparison.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["chains"]["arbitrum"]["agreement"]["identical"] = False
            data["chains"]["arbitrum"]["agreement"]["missing_in_second"] = 3
            path.write_text(json.dumps(data), encoding="utf-8")
            payload = build(root, use_cache=False)
        self.assertFalse(payload["second_source"]["all_identical"])
        self.assertTrue(any("与第二来源不一致" in warning for warning in payload["warnings"]))

    def test_full_compare_flags_missing_extra_and_field_mismatch(self):
        from verify_evm_second_source import compare_full

        primary = {("0x" + "a" * 64, 1): {"address": ADDRESS_A, "event_type": "freezing", "block_number": 10,
                                          "block_time_utc": "2024-01-05T00:00:00Z", "contract": "0x" + "f" * 40}}
        identical = dict(primary)
        agreement, differences = compare_full(primary, identical, "arbitrum")
        self.assertTrue(agreement["identical"])
        self.assertEqual((agreement["matched"], agreement["missing_in_second"]), (1, 0))

        changed = {("0x" + "a" * 64, 1): {**primary[("0x" + "a" * 64, 1)], "block_number": 11}}
        agreement, differences = compare_full(primary, changed, "arbitrum")
        self.assertFalse(agreement["identical"])
        self.assertEqual(agreement["field_mismatch_keys"], 1)
        self.assertEqual(differences[0]["field"], "block_number")

        agreement, differences = compare_full(primary, {}, "arbitrum")
        self.assertEqual(agreement["missing_in_second"], 1)

        extra = {("0x" + "b" * 64, 0): primary[("0x" + "a" * 64, 1)]}
        agreement, differences = compare_full(primary, extra, "arbitrum")
        self.assertEqual(agreement["extra_in_second"], 1)
        self.assertEqual(agreement["missing_in_second"], 1)

    def test_stratified_sample_is_monthly_and_deterministic(self):
        from verify_evm_second_source import stratified_sample

        rows = []
        for month, count in (("2024-01", 5), ("2024-02", 3)):
            for index in range(count):
                rows.append({"transaction_hash": f"0x{index:064x}", "log_index": index,
                             "block_number": 100 + index, "block_time_utc": f"{month}-05T00:00:00Z"})
        first = stratified_sample(rows, per_month=2, limit=0)
        self.assertEqual(len(first), 4)
        self.assertEqual(stratified_sample(rows, per_month=2, limit=0), first)
        self.assertEqual({row["block_time_utc"][:7] for row in first}, {"2024-01", "2024-02"})
        self.assertEqual(len(stratified_sample(rows, per_month=99, limit=0)), len(rows))
        self.assertEqual(len(stratified_sample(rows, per_month=2, limit=3)), 3)


class TrackerCoverageTest(unittest.TestCase):
    def test_block_is_exposed_with_yearly_breakdown(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        block = payload["tracker_coverage"]
        self.assertEqual(block["coverage"]["freezing_coverage_pct"], 66.67)
        self.assertEqual(block["coverage"]["freezing_missing_in_tracker"], 1)
        self.assertEqual(block["coverage"]["by_year"]["2024"]["matched"], 2)
        self.assertEqual(len(block["file"]["sha256"]), 64)

    def test_missing_coverage_degrades_to_null(self):
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            (root / "data/observations/expansion/tracker_coverage.json").unlink()
            payload = build(root, use_cache=False)
        self.assertIsNone(payload["tracker_coverage"])
        self.assertTrue(any("tracker_coverage: 未找到" in warning for warning in payload["warnings"]))

    def test_compare_is_symmetric_and_counts_both_directions(self):
        from compare_tracker_coverage import compare

        start_ms, end_ms = 1704067200000, 1790812800000
        ours = [
            {"transaction_hash": "tx1", "timestamp": 1704412800, "time_utc": "2024-01-05T00:00:00Z",
             "address": "0xa", "event_type": "freezing"},
            {"transaction_hash": "tx2", "timestamp": 1707523200, "time_utc": "2024-02-10T00:00:00Z",
             "address": "0xb", "event_type": "freezing"},
            {"transaction_hash": "tx9", "timestamp": 1708819200, "time_utc": "2024-02-25T00:00:00Z",
             "address": "0xa", "event_type": "unfreezing"},
        ]
        tracker = [
            {"transaction_hash": "tx1", "timestamp": 1704412800, "time_utc": "2024-01-05T00:00:00Z",
             "address": "0xa", "token": "USDT", "amount_raw": "1"},
            {"transaction_hash": "tx3", "timestamp": 1704412900, "time_utc": "2024-01-05T00:01:40Z",
             "address": "0xc", "token": "USDT", "amount_raw": "2"},
            {"transaction_hash": "tx3", "timestamp": 1704412900, "time_utc": "2024-01-05T00:01:40Z",
             "address": "0xc", "token": "USDT", "amount_raw": "2"},
        ]
        coverage, evidence = compare(ours, tracker, start_ms, end_ms)
        self.assertEqual(coverage["ours_freezing"], 2)
        self.assertEqual(coverage["freezing_matched_in_tracker"], 1)
        self.assertEqual(coverage["freezing_missing_in_tracker"], 1)
        self.assertEqual(coverage["freezing_coverage_pct"], 50.0)
        self.assertEqual(coverage["tracker_rows_in_window"], 3)
        self.assertEqual(coverage["tracker_rows_in_window_unmatched"], 2)
        self.assertEqual(coverage["duplicate_transaction_hashes"], 1)
        self.assertEqual(coverage["duplicate_extra_rows"], 1)
        self.assertEqual(coverage["by_year"]["2024"], {"ours": 2, "matched": 1, "coverage_pct": 50.0})
        self.assertEqual([row["side"] for row in evidence].count("ours_missing"), 1)
        self.assertEqual([row["side"] for row in evidence].count("tracker_unmatched"), 2)


class SanctionsMultiListTest(unittest.TestCase):
    def test_tron_base58_round_trip_matches_known_address(self):
        from compare_sanctions_lists import tron_hex_to_base58

        self.assertEqual(tron_hex_to_base58("0x" + "a614f803b6fd780986a42c78ec9c7f77e6ded13c"),
                         "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t")

    def test_compare_separates_ofac_from_other_lists(self):
        from compare_sanctions_lists import compare

        wallets = {
            "0x" + "a" * 40: {"lists": {"us_ofac_sdn"}, "caption": "A", "entity_id": "e1"},
            "0x" + "b" * 40: {"lists": {"il_mod_crypto"}, "caption": "B", "entity_id": "e2"},
            "T" + "1" * 33: {"lists": {"us_ofac_sdn"}, "caption": "C", "entity_id": "e3"},
        }
        addresses = {"ethereum": {"0x" + "a" * 40, "0x" + "b" * 40, "0x" + "c" * 40}}
        chains, matches = compare(wallets, addresses)
        self.assertEqual(chains["ethereum"]["addresses"], 3)
        self.assertEqual(chains["ethereum"]["matched_any"], 2)
        self.assertEqual(chains["ethereum"]["matched_ofac"], 1)
        self.assertEqual(chains["ethereum"]["matched_only_other_lists"], 1)
        self.assertEqual(len(matches), 2)

    def test_block_is_exposed_and_missing_is_warned(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        block = payload["sanctions_multi_list"]
        self.assertEqual(block["chains"]["tron"]["matched_only_other_lists"], 40)
        self.assertEqual(block["source"]["wallets"], 100)
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            (root / "data/observations/expansion/sanctions_multi_list.json").unlink()
            payload = build(root, use_cache=False)
        self.assertIsNone(payload["sanctions_multi_list"])
        self.assertTrue(any("sanctions: 未找到多名单匹配结果" in w for w in payload["warnings"]))


class CourtDocketsTest(unittest.TestCase):
    def test_extract_addresses_normalizes_and_dedupes(self):
        from collect_courtlistener_dockets import extract_addresses

        text = ("Wallet 0xABCDEF0123456789abcdef0123456789ABCDEF01 and again "
                "0xabcdef0123456789abcdef0123456789abcdef01; TRON TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t; "
                "not an address 0x1234")
        evm, tron = extract_addresses(text)
        self.assertEqual(evm, {"0xabcdef0123456789abcdef0123456789abcdef01"})
        self.assertEqual(tron, {"TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"})

    def test_match_records_links_evm_and_tron(self):
        from collect_courtlistener_dockets import match_records

        record = {"docket_id": 1, "case_name": "Case", "docket_number": "2:24-cv-1", "court": "C.D. Cal",
                  "document_id": 7, "document_sha256": "b" * 64,
                  "evm": [ADDRESS_A], "tron": ["TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"]}
        ours = {"ethereum": {ADDRESS_A}, "tron": {"0x" + "a614f803b6fd780986a42c78ec9c7f77e6ded13c"}}
        matches = match_records([record], ours, ROOT)
        self.assertEqual({(m["chain"], m["address"]) for m in matches},
                         {("ethereum", ADDRESS_A), ("tron", "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t")})
        self.assertEqual(matches[0]["docket_number"], "2:24-cv-1")

    def test_block_is_exposed_and_missing_is_warned(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        block = payload["court_dockets"]
        self.assertEqual(block["totals"]["addresses_in_our_tables"], 1)
        self.assertEqual(block["dockets"][0]["matched_addresses"], 1)
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            (root / "data/observations/expansion/court_dockets.json").unlink()
            payload = build(root, use_cache=False)
        self.assertIsNone(payload["court_dockets"])
        self.assertTrue(any("courts: 未找到 CourtListener" in w for w in payload["warnings"]))


class ExchangeDailyTest(unittest.TestCase):
    def test_daily_series_and_hot_wallet_variant(self):
        from expansion_overview import deposit_labels_block, exchange_daily_block

        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            daily = exchange_daily_block(root)
            deposit = deposit_labels_block(root)
        cohort = daily["cohorts"]["oct29_2026_cluster"]
        self.assertAlmostEqual(cohort["checkpoints"]["-1"]["share"], 0.6)  # 400+500 / 1000+500
        self.assertAlmostEqual(cohort["checkpoints"]["-1"]["share_excluding_hot_wallet"], 0.4)
        self.assertEqual(daily["cohorts"]["oct29_2026_cluster"]["top_entities"][0]["entity"], "Binance")
        self.assertEqual(deposit["frozen_addresses"]["total"], 1)
        self.assertEqual(deposit["frozen_addresses"]["by_entity"][0]["entity"], "Kraken")
        self.assertEqual(deposit["seed_counterparties"]["unique_addresses"], 1)


class PostUnfreezeTest(unittest.TestCase):
    def test_cohort_aggregation_and_l2_finding(self):
        from expansion_overview import l2_prefreeze_block, post_unfreeze_block

        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            post = post_unfreeze_block(root)
            l2 = l2_prefreeze_block(root)
        van_loon = post["cohorts"]["van_loon_2025"]
        self.assertEqual(van_loon["events_with_activity"], 1)
        self.assertEqual(van_loon["labeled_share_after"], 0.958717 if False else 1.0)
        self.assertEqual(van_loon["hot_share_of_labeled"], 1.0)
        self.assertEqual(van_loon["median_first_outflow_hours"], 2.0)
        other = post["cohorts"]["other"]
        self.assertEqual(other["with_outflow_after"], 0)
        self.assertAlmostEqual(other["labeled_share_before"], 0.5)
        self.assertEqual(l2["chains"]["base"]["addresses_with_outflow_30d"], 1)
        self.assertAlmostEqual(l2["chains"]["base"]["labeled_share_30d"], 0.4)
        self.assertEqual(l2["chains"]["base"]["entities"][0]["entity"], "Coinbase")


class ExchangeEntitiesTest(unittest.TestCase):
    def test_block_splits_entities_and_controls_for_prior_window(self):
        from expansion_overview import exchange_entities_block

        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            block = exchange_entities_block(root)
        self.assertIsNotNone(block)
        cohort = block["cohorts"]["oct29_2026_cluster"]
        self.assertAlmostEqual(cohort["labeled_share_30d"], 0.2, places=6)
        self.assertAlmostEqual(cohort["labeled_share_prior30d"], 0.15, places=6)
        self.assertEqual(cohort["top_entities"][0]["entity"], "Kraken")
        self.assertEqual(cohort["by_label_type"]["deposit"], "300.000000")
        self.assertEqual(cohort["excluding_hot_wallet"]["labeled_share_30d"], 0.3)
        self.assertEqual(cohort["reconcile"]["match"], None)  # 无敏感性文件时不做核对
        self.assertEqual(block["reconcile"]["mismatched"], [])

    def test_reconcile_flags_mismatch_with_published_share(self):
        from expansion_overview import exchange_entities_block

        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            write_json(root / "data/observations/expansion/outflow_window_sensitivity.json",
                       {"cohorts": {"oct29_2026_cluster": {"by_window": {"30d": {"labeled_share": "0.9"}}}}})
            block = exchange_entities_block(root)
        self.assertEqual(block["reconcile"]["mismatched"], ["oct29_2026_cluster"])
        self.assertFalse(block["cohorts"]["oct29_2026_cluster"]["reconcile"]["match"])


class WalletGraphTest(unittest.TestCase):
    def test_disjoint_set_and_cluster_purity(self):
        from analyze_wallet_graph import build_clusters

        seeds = {
            "0x" + "1" * 40: {"address": "0x" + "1" * 40, "cohort": "ofac_matched_starts", "freeze_time_utc": ""},
            "0x" + "2" * 40: {"address": "0x" + "2" * 40, "cohort": "ofac_matched_starts", "freeze_time_utc": ""},
            "0x" + "3" * 40: {"address": "0x" + "3" * 40, "cohort": "oct29_2026_cluster", "freeze_time_utc": ""},
        }
        edges = [
            {"counterparty": "0x" + "a" * 40, "seeds": 2, "members": ["0x" + "1" * 40, "0x" + "2" * 40],
             "cohorts": ["ofac_matched_starts"], "amount_raw": 100, "transfers": 1},
        ]
        labels = {"0x" + "a" * 40: "Binance"}
        entities = {"0x" + "1" * 40: "Lazarus Group", "0x" + "2" * 40: "Lazarus Group"}
        clusters, totals = build_clusters(seeds, edges, labels, entities)
        self.assertEqual(totals["clusters"], 1)
        self.assertEqual(totals["clustered_seeds"], 2)
        self.assertEqual(totals["unclustered_seeds"], 1)
        cluster = clusters[0]
        self.assertEqual(cluster["dominant_entity"], "Lazarus Group")
        self.assertEqual(cluster["entity_purity"], 1.0)
        self.assertEqual(cluster["top_counterparties"][0]["label"], "Binance")

    def test_seed_list_is_parsed_from_dune_array_syntax(self):
        from analyze_wallet_graph import load_edges

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "edges.csv"
            path.write_text("counterparty,seeds,seed_list,cohorts,amount_raw,transfers\n"
                            f"0x{'a'*40},2,[{ADDRESS_A} {ADDRESS_B}],[\'ofac_matched_starts\'],1000,3\n",
                            encoding="utf-8")
            edges = load_edges(path)
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0]["members"], [ADDRESS_A, ADDRESS_B])
        self.assertEqual(edges[0]["seeds"], 2)
        self.assertEqual(edges[0]["amount_raw"], 1000)

    def test_block_is_exposed_and_missing_is_warned(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        block = payload["wallet_graph"]
        self.assertEqual(block["totals"]["mean_entity_purity"], 1.0)
        self.assertEqual(block["clusters"][0]["dominant_entity"], "Lazarus Group")
        self.assertEqual(block["excluded_seeds"], ["0x28c6c06298d514db089934071355e5743bf21d60"])
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            (root / "data/observations/expansion/wallet_graph.json").unlink()
            payload = build(root, use_cache=False)
        self.assertIsNone(payload["wallet_graph"])
        self.assertTrue(any("wallet_graph: 未找到转账图聚类结果" in w for w in payload["warnings"]))


class OutflowSensitivityTest(unittest.TestCase):
    def test_aggregate_computes_shares_and_flags_empty_windows(self):
        from analyze_outflow_window_sensitivity import aggregate, share, token

        self.assertEqual(token(103966679), "103.966679")
        self.assertIsNone(share(0, 0))
        self.assertEqual(share(1, 4), "0.25")
        windows = ("6h", "12h", "1d", "3d", "7d", "30d")
        rows = []
        for gross_6h, labeled_6h, gross_1d, labeled_1d in ((0, 0, 0, 0), (100, 25, 200, 50)):
            row = {}
            for window in windows:
                row[f"gross_{window}_raw"] = gross_6h if window == "6h" else gross_1d if window == "1d" else 0
                row[f"labeled_{window}_raw"] = labeled_6h if window == "6h" else labeled_1d if window == "1d" else 0
            rows.append(row)
        block = aggregate(rows)
        self.assertEqual(block["events"], 2)
        self.assertEqual(block["by_window"]["6h"]["labeled_share"], "0.25")
        self.assertEqual(block["by_window"]["6h"]["events_with_outflow"], 1)
        self.assertEqual(block["by_window"]["1d"]["gross_token"], "0.0002")

    def test_block_is_exposed_with_hot_wallet_variant(self):
        with tempfile.TemporaryDirectory() as td:
            payload = build(fixture_root(Path(td)), use_cache=False)
        block = payload["outflow_sensitivity"]
        self.assertEqual(block["windows"], ["6h", "1d", "7d"])
        self.assertIsNone(block["cohorts"]["ofac_matched_starts"]["by_window"]["6h"]["labeled_share"])
        self.assertEqual(block["cohorts"]["oct29_2026_cluster"]["excluding_hot_wallet"]["by_window"]["6h"]["labeled_share"], "0.01")
        self.assertEqual(block["source"]["execution_id"], "01M8EHE2SXC2P83WSDYQG2HQ34")

    def test_missing_sensitivity_is_warned(self):
        with tempfile.TemporaryDirectory() as td:
            root = fixture_root(Path(td))
            (root / "data/observations/expansion/outflow_window_sensitivity.json").unlink()
            payload = build(root, use_cache=False)
        self.assertIsNone(payload["outflow_sensitivity"])
        self.assertTrue(any("outflows: 未找到窗口敏感性结果" in w for w in payload["warnings"]))


class OutflowImporterTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def dune_csv(self, name: str, rows: list[dict]) -> Path:
        return write_csv(self.root / name, DUNE_FIELDS, rows)

    def test_nil_values_are_zero_and_times_are_utc(self):
        path = self.dune_csv("ofac.csv", [
            dict(address=ADDRESS_A, token="usdt", freeze_time="2023-10-19 20:37:35",
                 gross_1d_raw="0", gross_7d_raw="<nil>", labeled_1d_raw="0", labeled_7d_raw="0",
                 transfer_count="0"),
        ])
        rows = normalize_rows(path, "ofac_matched_starts")
        self.assertEqual(rows[0]["freeze_time_utc"], "2023-10-19T20:37:35Z")
        self.assertEqual(rows[0]["gross_7d_raw"], 0)
        self.assertEqual(rows[0]["token"], "USDT")
        self.assertEqual(rows[0]["address"], ADDRESS_A)

    def test_import_reproduces_published_totals_and_writes_artifacts(self):
        ofac = self.dune_csv("ofac.csv", [
            dict(address=ADDRESS_A, token="USDT", freeze_time="2023-10-19 20:37:35", gross_1d_raw="0",
                 gross_7d_raw="100000000", labeled_1d_raw="0", labeled_7d_raw="0", transfer_count="1"),
            dict(address=ADDRESS_B, token="USDC", freeze_time="2023-11-01 00:00:00", gross_1d_raw="0",
                 gross_7d_raw="3966679", labeled_1d_raw="0", labeled_7d_raw="0", transfer_count="1"),
        ])
        published = write_json(self.root / "ofac_summary.json", {
            "rows": 2,
            "totals": {"gross_1d_raw": {"raw": "0"}, "gross_7d_raw": {"raw": "103966679"},
                       "labeled_1d_raw": {"raw": "0"}, "labeled_7d_raw": {"raw": "0"}},
            "labeled_share_1d": None, "labeled_share_7d": "0",
        })
        cluster = self.dune_csv("cluster.csv", [
            dict(address="0x28c6c06298d514db089934071355e5743bf21d60", token="USDT",
                 freeze_time="2026-10-29 22:06:23", gross_1d_raw="500000000000", gross_7d_raw="500000000000",
                 labeled_1d_raw="100000000000", labeled_7d_raw="100000000000", transfer_count="11"),
            dict(address=ADDRESS_C, token="USDT", freeze_time="2026-10-29 21:01:35", gross_1d_raw="0",
                 gross_7d_raw="0", labeled_1d_raw="0", labeled_7d_raw="0", transfer_count="0"),
        ])
        published_cluster = write_json(self.root / "cluster_summary.json", {
            "gross_1d_raw": {"raw": "500000000000"}, "gross_7d_raw": {"raw": "500000000000"},
            "labeled_1d_raw": {"raw": "100000000000"}, "labeled_7d_raw": {"raw": "100000000000"},
            "labeled_share_1d": "0.2", "labeled_share_7d": "0.2",
            "excluding_0x28c6": {"gross_1d_raw": {"raw": "0"}, "gross_7d_raw": {"raw": "0"},
                                 "labeled_1d_raw": {"raw": "0"}, "labeled_7d_raw": {"raw": "0"}},
        })
        output = self.root / "out/exchange_outflows.csv"
        summary = import_outflows(ofac, published, cluster, published_cluster, output,
                                  cluster_execution="01TESTCLUSTER")
        self.assertTrue(output.is_file())
        self.assertEqual(summary["cohorts"]["ofac_matched_starts"]["events"], 2)
        self.assertEqual(summary["cohorts"]["ofac_matched_starts"]["windows"]["7d"]["gross_token"], "103.966679")
        exclusion = summary["cohorts"]["oct29_2026_cluster"]["excluding_hot_wallet"]
        self.assertEqual(exclusion["events"], 1)
        self.assertEqual(exclusion["windows"]["1d"]["gross_token"], "0")
        self.assertEqual(summary["executions"]["cluster"], "01TESTCLUSTER")
        self.assertEqual(len(summary["output_sha256"]), 64)

    def test_published_total_mismatch_aborts_the_import(self):
        ofac = self.dune_csv("ofac.csv", [
            dict(address=ADDRESS_A, token="USDT", freeze_time="2023-10-19 20:37:35", gross_1d_raw="0",
                 gross_7d_raw="100000000", labeled_1d_raw="0", labeled_7d_raw="0", transfer_count="1"),
        ])
        published = write_json(self.root / "ofac_summary.json", {
            "rows": 1, "totals": {"gross_7d_raw": {"raw": "999999999"}},
        })
        cluster = self.dune_csv("cluster.csv", [
            dict(address=ADDRESS_C, token="USDT", freeze_time="2026-10-29 21:01:35", gross_1d_raw="0",
                 gross_7d_raw="0", labeled_1d_raw="0", labeled_7d_raw="0", transfer_count="0"),
        ])
        published_cluster = write_json(self.root / "cluster_summary.json",
                                       {"gross_1d_raw": {"raw": "0"}, "gross_7d_raw": {"raw": "0"}})
        with self.assertRaisesRegex(ValueError, "does not reproduce the published Dune totals"):
            import_outflows(ofac, published, cluster, published_cluster, self.root / "out.csv")

    def test_zero_gross_share_is_null(self):
        self.assertIsNone(share_str(0, 0))
        self.assertEqual(share_str(50, 200), "0.25")


class DashboardContractTest(unittest.TestCase):
    def test_overview_exposes_expansion_block(self):
        from dashboard import overview

        view = overview({}, 120)
        self.assertIn("expansion", view)
        expansion = view["expansion"]
        self.assertIsNotNone(expansion)
        self.assertEqual(expansion["schema_version"], expansion_overview.SCHEMA_VERSION)
        self.assertIn("chains", expansion)
        self.assertIn("warnings", expansion)


if __name__ == "__main__":
    unittest.main()
