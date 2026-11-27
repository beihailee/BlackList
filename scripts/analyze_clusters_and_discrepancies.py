#!/usr/bin/env python3
"""Offline wallet-cluster, judicial-linkage, and public-tracker discrepancy audit.

Uses Python 3.10+ standard library only on bundled derived/aligned tables so every
metric can be reproduced deterministically offline without network access.
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_EVENTS = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20/events.csv"
D2_FULL = ROOT / "data/derived/d2_population_full.csv"
ALIGNED_EVENTS = ROOT / "data/observations/aligned-study/events.csv"
ALIGNED_SUMMARY = ROOT / "data/observations/aligned-study/summary.json"
COURT_CSV = ROOT / "data/observations/extensions/court_filings_and_disclosures.csv"
OUT_JSON = ROOT / "data/observations/extensions/wallet_cluster_and_tracker_audit.json"

MILLION = Decimal("1000000")

# Verified Tornado Cash core contract addresses (previously OFAC-designated Aug/Nov 2022,
# delisted by OFAC on 2025-03-21 following Van Loon v. Treasury, 122 F.4th 549 (5th Cir. 2024))
TORNADO_CASH_ANCHOR_ADDRESSES = (
    "0x8589427373d6d84e98730d7795d8f6f8731fda16",  # Router
    "0x722122df12d4e14e13ac3b6895a86e84145b6967",  # Proxy
    "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b",  # Router v2
    "0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936",  # 1 ETH pool
    "0x910cbd523d972eb0a6f4cae4618ad62622b39dbf",  # 10 ETH pool
    "0xa160cdab225685da1d56aa342ad8841c3b53f291",  # 100 ETH pool
    "0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc",  # 0.1 ETH pool
    "0x4736dcf1b7a3d580672cce6e7c65cd5cc9cfba9d",  # 1000 USDC pool
)


def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def to_dec(val: str | None) -> Decimal:
    return Decimal(val) if val else Decimal("0")


def cluster_stats(rows: list[dict], time_col: str, val_col: str | None = None) -> dict:
    by_day: dict[str, list[dict]] = defaultdict(list)
    by_block: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        day = parse_iso(row[time_col]).strftime("%Y-%m-%d")
        by_day[day].append(row)
        by_block[str(row["block_number"])].append(row)

    sorted_rows = sorted(rows, key=lambda r: parse_iso(r[time_col]))
    bursts: list[list[tuple[float, dict]]] = []
    for row in sorted_rows:
        ts = parse_iso(row[time_col]).timestamp()
        if not bursts or (ts - bursts[-1][-1][0]) > 3600:
            bursts.append([(ts, row)])
        else:
            bursts[-1].append((ts, row))

    n = len(rows)
    s1 = sum(len(v) for v in by_day.values() if len(v) == 1)
    s2_9 = sum(len(v) for v in by_day.values() if 2 <= len(v) <= 9)
    s10 = sum(len(v) for v in by_day.values() if len(v) >= 10)
    b1 = sum(len(b) for b in bursts if len(b) == 1)
    b2_9 = sum(len(b) for b in bursts if 2 <= len(b) <= 9)
    b10 = sum(len(b) for b in bursts if len(b) >= 10)
    same_block_multi = sum(len(v) for v in by_block.values() if len(v) >= 2)

    out: dict = {
        "n_events": n,
        "unique_utc_days": len(by_day),
        "same_day": {
            "singleton_count": s1,
            "singleton_pct": round(s1 / n * 100, 2) if n else 0.0,
            "small_batch_2_9_count": s2_9,
            "small_batch_2_9_pct": round(s2_9 / n * 100, 2) if n else 0.0,
            "large_batch_ge10_count": s10,
            "large_batch_ge10_pct": round(s10 / n * 100, 2) if n else 0.0,
            "multi_addr_ge2_count": n - s1,
            "multi_addr_ge2_pct": round((n - s1) / n * 100, 2) if n else 0.0,
        },
        "one_hour_burst": {
            "n_bursts": len(bursts),
            "singleton_count": b1,
            "small_batch_2_9_count": b2_9,
            "large_batch_ge10_count": b10,
            "multi_addr_ge2_count": n - b1,
            "multi_addr_ge2_pct": round((n - b1) / n * 100, 2) if n else 0.0,
        },
        "same_block_multi_count": same_block_multi,
        "same_block_multi_pct": round(same_block_multi / n * 100, 2) if n else 0.0,
    }

    if val_col:
        total_val = sum((to_dec(r.get(val_col)) for r in rows), Decimal("0"))
        multi_val = sum(
            (to_dec(r.get(val_col)) for v in by_day.values() if len(v) >= 2 for r in v),
            Decimal("0"),
        )
        large_val = sum(
            (to_dec(r.get(val_col)) for v in by_day.values() if len(v) >= 10 for r in v),
            Decimal("0"),
        )
        out["value_usd_millions"] = {
            "total": float(round(total_val / MILLION, 2)),
            "same_day_multi_ge2": float(round(multi_val / MILLION, 2)),
            "same_day_multi_ge2_pct": round(float(multi_val / total_val * 100), 2) if total_val > 0 else 0.0,
            "same_day_large_ge10": float(round(large_val / MILLION, 2)),
            "same_day_large_ge10_pct": round(float(large_val / total_val * 100), 2) if total_val > 0 else 0.0,
        }

    top_days = sorted(by_day.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5]
    out["top_5_utc_days"] = [
        {
            "utc_date": day,
            "count": len(items),
            **(
                {"d1_usd_millions": float(round(sum((to_dec(r.get(val_col)) for r in items), Decimal("0")) / MILLION, 2))}
                if val_col
                else {}
            ),
        }
        for day, items in top_days
    ]
    return out


def compute_audit() -> dict:
    with CORE_EVENTS.open(newline="", encoding="utf-8") as fh:
        eth_rows = list(csv.DictReader(fh))
    with D2_FULL.open(newline="", encoding="utf-8") as fh:
        d2_rows = list(csv.DictReader(fh))
    with ALIGNED_EVENTS.open(newline="", encoding="utf-8") as fh:
        aligned_rows = list(csv.DictReader(fh))
    aligned_summary = json.loads(ALIGNED_SUMMARY.read_text(encoding="utf-8"))
    with COURT_CSV.open(newline="", encoding="utf-8") as fh:
        court_rows = list(csv.DictReader(fh))

    starts = [r for r in eth_rows if r["event_class"] == "freezing" and r["blacklist_transition"] == "true"]
    non_trans = [r for r in eth_rows if r["event_class"] == "freezing" and r["blacklist_transition"] != "true"]
    unfreezes = [r for r in eth_rows if r["event_class"] == "unfreezing" and r["blacklist_transition"] == "true"]
    burns = [r for r in eth_rows if r["event_class"] == "destruction"]

    eth_usdt_starts = [r for r in starts if r["token_symbol"] == "USDT"]
    eth_usdc_starts = [r for r in starts if r["token_symbol"] == "USDC"]
    eth_usdt_unfreezes = [r for r in unfreezes if r["token_symbol"] == "USDT"]
    eth_usdc_unfreezes = [r for r in unfreezes if r["token_symbol"] == "USDC"]
    tron_aligned_adds = [r for r in aligned_rows if r["chain"] == "tron" and r["event_type"] == "freezing"]

    # Cross-issuer dual-blacklisted 329 starts
    usdt_first: dict[str, tuple[datetime, Decimal]] = {}
    usdc_first: dict[str, tuple[datetime, Decimal]] = {}
    for r in starts:
        addr = r["affected_address"].lower()
        dt = parse_iso(r["block_time_utc"])
        val = to_dec(r.get("balance_pre_event_token"))
        target = usdt_first if r["token_symbol"] == "USDT" else usdc_first
        if addr not in target or dt < target[addr][0]:
            target[addr] = (dt, val)

    dual_addrs = sorted(set(usdt_first) & set(usdc_first))
    lags_sec: list[float] = []
    tether_first = circle_first = same_sec = within_24h = same_utc_day = within_7d = 0
    dual_d1_usdt = Decimal("0")
    dual_d1_usdc = Decimal("0")
    for addr in dual_addrs:
        tu, vu = usdt_first[addr]
        tc, vc = usdc_first[addr]
        dual_d1_usdt += vu
        dual_d1_usdc += vc
        diff = (tc - tu).total_seconds()
        lags_sec.append(abs(diff))
        if diff > 0:
            tether_first += 1
        elif diff < 0:
            circle_first += 1
        else:
            same_sec += 1
        if abs(diff) <= 86400:
            within_24h += 1
        if tu.date() == tc.date():
            same_utc_day += 1
        if abs(diff) <= 7 * 86400:
            within_7d += 1
    lags_sec.sort()
    mid = len(lags_sec) // 2
    median_abs_lag_sec = lags_sec[mid] if len(lags_sec) % 2 == 1 else (lags_sec[mid - 1] + lags_sec[mid]) / 2

    # Judicial linkage 1: Van Loon v. Treasury (Tornado Cash OFAC delisting 2025-03-21)
    u22 = {r["affected_address"].lower() for r in eth_usdc_unfreezes if r["block_time_utc"].startswith("2025-03-22")}
    u24 = {r["affected_address"].lower() for r in eth_usdt_unfreezes if r["block_time_utc"].startswith("2025-03-24")}
    tc_overlap = u22 & u24
    tc_usdc_orig = Counter(
        r["block_time_utc"][:10] for r in eth_usdc_starts if r["affected_address"].lower() in tc_overlap
    )
    tc_usdt_orig = Counter(
        r["block_time_utc"][:10] for r in eth_usdt_starts if r["affected_address"].lower() in tc_overlap
    )
    anchors_verified = sum(1 for a in TORNADO_CASH_ANCHOR_ADDRESSES if a in tc_overlap)

    # Secondary coordinated unfreezing wave (2026-05-12 USDC & 2026-05-14 USDT)
    u512 = {r["affected_address"].lower() for r in eth_usdc_unfreezes if r["block_time_utc"].startswith("2026-05-12")}
    u514 = {r["affected_address"].lower() for r in eth_usdt_unfreezes if r["block_time_utc"].startswith("2026-05-14")}

    # Judicial linkage 2: DOJ D.D.C. $225.36M civil forfeiture complaint (2025-06-18)
    f_1120 = [r for r in eth_usdt_starts if r["block_time_utc"].startswith("2023-11-20")]
    f_1120_addrs = {r["affected_address"].lower() for r in f_1120}
    f_1120_d1 = sum((to_dec(r.get("balance_pre_event_token")) for r in f_1120), Decimal("0"))
    b_1120 = [
        r for r in burns
        if r["token_symbol"] == "USDT"
        and r["affected_address"].lower() in f_1120_addrs
        and r["block_time_utc"].startswith("2025-06-18")
    ]
    u_1120 = [
        r for r in eth_usdt_unfreezes
        if r["affected_address"].lower() in f_1120_addrs
        and r["block_time_utc"].startswith("2025-06-18")
    ]
    b_1120_exact = sum((to_dec(r.get("destruction_amount_token")) for r in b_1120), Decimal("0"))

    # Tracker discrepancy reconciliation
    burned_usdt_addrs = {r["affected_address"].lower() for r in burns if r["token_symbol"] == "USDT"}
    d2_usdt = [r for r in d2_rows if r["token_symbol"] == "USDT"]
    d2_usdc = [r for r in d2_rows if r["token_symbol"] == "USDC"]
    d2_usdt_burned = [r for r in d2_usdt if r["address"].lower() in burned_usdt_addrs]

    d1_usdt_total = sum((to_dec(r.get("balance_pre_event_token")) for r in eth_usdt_starts), Decimal("0"))
    d1_usdc_total = sum((to_dec(r.get("balance_pre_event_token")) for r in eth_usdc_starts), Decimal("0"))
    d2_usdt_total = sum((to_dec(r.get("balance_at_cutoff_token")) for r in d2_usdt), Decimal("0"))
    d2_usdc_total = sum((to_dec(r.get("balance_at_cutoff_token")) for r in d2_usdc), Decimal("0"))
    d2_burned_total = sum((to_dec(r.get("balance_at_cutoff_token")) for r in d2_usdt_burned), Decimal("0"))

    chains_by_name = {c["chain"]: c for c in aligned_summary["chains"]}
    eth_al = chains_by_name["ethereum"]
    tron_al = chains_by_name["tron"]
    tron_overlap = tron_al["two_values_agree"] + tron_al["two_values_differ"]

    return {
        "schema_version": "wallet_cluster_and_tracker_audit.v1",
        "batch_clustering": {
            "eth_usdt_freeze_starts_6_4y": cluster_stats(eth_usdt_starts, "block_time_utc", "balance_pre_event_token"),
            "eth_usdc_freeze_starts_6_4y": cluster_stats(eth_usdc_starts, "block_time_utc", "balance_pre_event_token"),
            "eth_usdt_unfreezes_6_4y": cluster_stats(eth_usdt_unfreezes, "block_time_utc"),
            "eth_usdc_unfreezes_6_4y": cluster_stats(eth_usdc_unfreezes, "block_time_utc"),
            "tron_usdt_additions_33m_aligned": cluster_stats(tron_aligned_adds, "block_time_utc"),
        },
        "cross_issuer_dual_blacklist": {
            "dual_address_count": len(dual_addrs),
            "tether_first_count": tether_first,
            "tether_first_pct": round(tether_first / len(dual_addrs) * 100, 2),
            "circle_first_count": circle_first,
            "circle_first_pct": round(circle_first / len(dual_addrs) * 100, 2),
            "same_second_count": same_sec,
            "within_24h_count": within_24h,
            "within_24h_pct": round(within_24h / len(dual_addrs) * 100, 2),
            "same_utc_day_count": same_utc_day,
            "same_utc_day_pct": round(same_utc_day / len(dual_addrs) * 100, 2),
            "within_7d_count": within_7d,
            "within_7d_pct": round(within_7d / len(dual_addrs) * 100, 2),
            "median_abs_lag_days": round(median_abs_lag_sec / 86400, 2),
            "dual_d1_usdt_millions": float(round(dual_d1_usdt / MILLION, 2)),
            "dual_d1_usdc_millions": float(round(dual_d1_usdc / MILLION, 2)),
            "dual_d1_usdt_share_pct": round(float(dual_d1_usdt / d1_usdt_total * 100), 2),
            "dual_d1_usdc_share_pct": round(float(dual_d1_usdc / d1_usdc_total * 100), 2),
        },
        "judicial_and_public_linkage": {
            "registry_case_count": len(court_rows),
            "match_tier_counts": dict(Counter(r["match_tier"] for r in court_rows)),
            "van_loon_tornado_cash_delisting": {
                "usdc_unfrozen_2025_03_22": len(u22),
                "usdt_unfrozen_2025_03_24": len(u24),
                "exact_dual_issuer_overlap": len(tc_overlap),
                "known_tornado_anchors_in_overlap": anchors_verified,
                "known_tornado_anchors_total": len(TORNADO_CASH_ANCHOR_ADDRESSES),
                "usdc_original_freeze_dates": dict(tc_usdc_orig),
                "usdt_original_freeze_dates": dict(tc_usdt_orig),
            },
            "may_2026_coordinated_unfreeze_wave": {
                "usdc_unfrozen_2026_05_12": len(u512),
                "usdt_unfrozen_2026_05_14": len(u514),
                "exact_dual_issuer_overlap": len(u512 & u514),
            },
            "doj_ddc_225m_civil_forfeiture": {
                "freeze_date_utc": "2023-11-20",
                "frozen_address_count": len(f_1120_addrs),
                "frozen_d1_usd_millions": float(round(f_1120_d1 / MILLION, 2)),
                "disposition_date_utc": "2025-06-18",
                "days_between_freeze_and_disposition": 576,
                "burned_address_count": len(b_1120),
                "unfrozen_address_count": len(u_1120),
                "burned_exact_usd": f"{b_1120_exact:.6f}",
                "burned_usd_millions": float(round(b_1120_exact / MILLION, 2)),
            },
        },
        "tracker_discrepancies": {
            "audit_verified_baseline_eth_6_4y": {
                "genuine_starts_total": len(starts),
                "genuine_starts_usdt": len(eth_usdt_starts),
                "genuine_starts_usdc": len(eth_usdc_starts),
                "active_d2_usdt_count": len(d2_usdt),
                "active_d2_usdc_count": len(d2_usdc),
                "d1_combined_usd_millions": float(round((d1_usdt_total + d1_usdc_total) / MILLION, 2)),
                "d2_combined_usd_millions": float(round((d2_usdt_total + d2_usdc_total) / MILLION, 2)),
            },
            "naive_raw_log_tracker_errors": {
                "r9_duplicate_non_transitions_total": len(non_trans),
                "r9_usdt": sum(1 for r in non_trans if r["token_symbol"] == "USDT"),
                "r9_usdc": sum(1 for r in non_trans if r["token_symbol"] == "USDC"),
                "burned_still_frozen_usdt_omitted_count": len(d2_usdt_burned),
                "burned_still_frozen_usdt_omitted_d2_millions": float(round(d2_burned_total / MILLION, 2)),
                "naive_d1_plus_d2_double_count_millions": float(
                    round((d1_usdt_total + d1_usdc_total + d2_usdt_total + d2_usdc_total) / MILLION, 2)
                ),
                "naive_d1_plus_d2_ratio_vs_d2": round(
                    float((d1_usdt_total + d1_usdc_total + d2_usdt_total + d2_usdc_total) / (d2_usdt_total + d2_usdc_total)),
                    2,
                ),
                "static_post_delisting_sdn_missed_tornado_addresses": len(tc_overlap),
            },
            "aligned_33m_external_trackers": {
                "eth_primary_additions": eth_al["freezing_logs"],
                "eth_usdt_lawyer_observations": eth_al["secondary_observations"],
                "eth_usdt_lawyer_shortfall_pct": round(
                    (eth_al["secondary_observations"] - eth_al["freezing_logs"]) / eth_al["freezing_logs"] * 100, 2
                ),
                "eth_usdt_lawyer_balance_agree": eth_al["two_values_agree"],
                "eth_usdt_lawyer_balance_differ": eth_al["two_values_differ"],
                "eth_usdt_lawyer_balance_differ_pct": round(
                    eth_al["two_values_differ"] / eth_al["secondary_observations"] * 100, 2
                ),
                "tron_primary_additions": tron_al["freezing_logs"],
                "tron_tronscan_observations": tron_al["tronscan_observations"],
                "tron_tronscan_shortfall_pct": round(
                    (tron_al["tronscan_observations"] - tron_al["freezing_logs"]) / tron_al["freezing_logs"] * 100, 2
                ),
                "tron_usdt_lawyer_observations": tron_al["secondary_observations"],
                "tron_usdt_lawyer_shortfall_pct": round(
                    (tron_al["secondary_observations"] - tron_al["freezing_logs"]) / tron_al["freezing_logs"] * 100, 2
                ),
                "tron_overlap_records": tron_overlap,
                "tron_overlap_agree": tron_al["two_values_agree"],
                "tron_overlap_differ": tron_al["two_values_differ"],
                "tron_overlap_differ_pct": round(tron_al["two_values_differ"] / tron_overlap * 100, 2),
            },
        },
    }


def main() -> None:
    result = compute_audit()
    OUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_JSON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
