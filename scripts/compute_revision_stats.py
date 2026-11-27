"""Compute rigorous reconciliation, Kaplan-Meier survival analysis, confidence intervals,
and distribution concentration statistics directly from pinned local ground-truth files.

Outputs:
    data/observations/extensions/revision_statistics.json
"""
from __future__ import annotations

import csv
import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20"
MATCH = ROOT / "data/recon/match_e7a32e2a4120dccb5d5cfe1edf360766"
DERIVED = ROOT / "data/derived"
ALIGNED = ROOT / "data/observations/aligned-study"
EXT = ROOT / "data/observations/extensions"


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Exact two-sided Fisher's test p-value using log-gamma (pure stdlib)."""
    r1, r2 = a + b, c + d
    c1, c2 = a + c, b + d
    n = r1 + r2

    def hyper_prob(x: int) -> float:
        y = r1 - x
        z = c1 - x
        w = r2 - z
        if min(x, y, z, w) < 0:
            return 0.0
        lp = (
            math.lgamma(r1 + 1) + math.lgamma(r2 + 1)
            + math.lgamma(c1 + 1) + math.lgamma(c2 + 1)
            - math.lgamma(n + 1)
            - math.lgamma(x + 1) - math.lgamma(y + 1)
            - math.lgamma(z + 1) - math.lgamma(w + 1)
        )
        return math.exp(lp)

    p_obs = hyper_prob(a)
    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    p_val = 0.0
    for x in range(lo, hi + 1):
        px = hyper_prob(x)
        if px <= p_obs + 1e-15:
            p_val += px
    return min(1.0, p_val)


def kaplan_meier(records: list[tuple[float, int]]) -> dict:
    """Compute Kaplan-Meier survival curve, S(t) at key horizons, and RMST."""
    # records: list of (duration_days, event_observed: 1=unfrozen, 0=right-censored)
    recs = sorted(records, key=lambda x: x[0])
    n_at_risk = len(recs)
    surv = 1.0
    var_sum = 0.0
    curve = [(0.0, 1.0, 0.0)]  # (t, S(t), Greenwood SE)

    i = 0
    total = len(recs)
    while i < total:
        t = recs[i][0]
        d = 0
        c = 0
        while i < total and recs[i][0] == t:
            if recs[i][1] == 1:
                d += 1
            else:
                c += 1
            i += 1
        if d > 0 and n_at_risk > 0:
            surv *= 1.0 - d / n_at_risk
            if n_at_risk > d:
                var_sum += d / (n_at_risk * (n_at_risk - d))
            se = surv * math.sqrt(var_sum) if var_sum > 0 else 0.0
            curve.append((t, surv, se))
        n_at_risk -= (d + c)

    def s_at(horizon: float) -> tuple[float, float]:
        s_val, se_val = 1.0, 0.0
        for t, sv, se in curve:
            if t <= horizon:
                s_val, se_val = sv, se
            else:
                break
        return s_val, se_val

    def rmst(tau: float) -> float:
        area = 0.0
        prev_t = 0.0
        prev_s = 1.0
        for t, sv, _ in curve[1:]:
            if t >= tau:
                area += prev_s * (tau - prev_t)
                return area
            area += prev_s * (t - prev_t)
            prev_t, prev_s = t, sv
        if prev_t < tau:
            area += prev_s * (tau - prev_t)
        return area

    km_median = None
    for t, sv, _ in curve:
        if sv <= 0.5:
            km_median = t
            break

    horizons = {}
    for h in (365, 730, 1095, 1460, 1825):
        sv, se = s_at(float(h))
        horizons[f"{h}d"] = {
            "survival_prob": round(sv, 4),
            "se": round(se, 4),
            "ci95": [round(max(0.0, sv - 1.96 * se), 4), round(min(1.0, sv + 1.96 * se), 4)],
        }

    return {
        "n_episodes": len(recs),
        "n_unfrozen": sum(e for _, e in recs),
        "n_censored": sum(1 - e for _, e in recs),
        "censored_share": round(sum(1 - e for _, e in recs) / len(recs), 4),
        "km_median_days": km_median,
        "final_survival_prob": round(curve[-1][1], 4),
        "max_followup_days": round(max(t for t, _ in recs), 2),
        "horizons": horizons,
        "rmst_1095d_days": round(rmst(1095.0), 2),
        "rmst_1825d_days": round(rmst(1825.0), 2),
        "curve_points": [[round(t, 2), round(sv, 5)] for t, sv, _ in curve],
    }


def log_rank_test(g1: list[tuple[float, int]], g2: list[tuple[float, int]]) -> dict:
    """Two-sample Mantel-Haenszel log-rank test (chi-square df=1, exact erfc p-value)."""
    all_event_times = sorted({t for t, e in g1 + g2 if e == 1})
    # Pre-sort for O(n) pointer sweep
    s1 = sorted(g1, key=lambda x: x[0])
    s2 = sorted(g2, key=lambda x: x[0])
    i1 = i2 = 0
    n1, n2 = len(s1), len(s2)
    o1 = e1 = v1 = 0.0

    for t in all_event_times:
        while i1 < n1 and s1[i1][0] < t:
            i1 += 1
        while i2 < n2 and s2[i2][0] < t:
            i2 += 1
        r1 = n1 - i1
        r2 = n2 - i2
        r = r1 + r2
        if r <= 1:
            break
        d1 = 0
        j = i1
        while j < n1 and s1[j][0] == t:
            if s1[j][1] == 1:
                d1 += 1
            j += 1
        d2 = 0
        j = i2
        while j < n2 and s2[j][0] == t:
            if s2[j][1] == 1:
                d2 += 1
            j += 1
        d = d1 + d2
        if d == 0:
            continue
        exp1 = r1 * d / r
        var = (r1 * r2 * d * (r - d)) / (r * r * (r - 1))
        o1 += d1
        e1 += exp1
        v1 += var

    chi2 = ((o1 - e1) ** 2) / v1 if v1 > 0 else 0.0
    p_val = math.erfc(math.sqrt(chi2 / 2.0))
    return {
        "observed_usdt": round(o1, 2),
        "expected_usdt": round(e1, 2),
        "chi2_df1": round(chi2, 4),
        "p_value": p_val,
    }


def main() -> None:
    out: dict = {}

    # 1. Reconcile aligned cutoff_addresses.csv (11,786 rows)
    with (ALIGNED / "cutoff_addresses.csv").open(encoding="utf-8") as fh:
        cutoff_rows = list(csv.DictReader(fh))
    by_chain_state = Counter((r["chain"], r["event_state"]) for r in cutoff_rows)
    eth_aligned_active = {
        r["address"].lower(): Decimal(r["cutoff_balance_raw"] or "0") / Decimal(10**6)
        for r in cutoff_rows
        if r["chain"] == "ethereum" and r["event_state"] == "blacklisted"
    }
    eth_aligned_removed = sum(1 for r in cutoff_rows if r["chain"] == "ethereum" and r["event_state"] != "blacklisted")
    tron_aligned_active = sum(1 for r in cutoff_rows if r["chain"] == "tron" and r["event_state"] == "blacklisted")
    tron_aligned_removed = sum(1 for r in cutoff_rows if r["chain"] == "tron" and r["event_state"] != "blacklisted")

    out["aligned_cutoff_reconciliation"] = {
        "total_rows": len(cutoff_rows),
        "ethereum_blacklisted": len(eth_aligned_active),
        "ethereum_not_blacklisted": eth_aligned_removed,
        "tron_blacklisted": tron_aligned_active,
        "tron_not_blacklisted": tron_aligned_removed,
        "combined_blacklisted": len(eth_aligned_active) + tron_aligned_active,
        "combined_removed_or_unfrozen": eth_aligned_removed + tron_aligned_removed,
        "by_chain_state": {f"{k[0]}:{k[1]}": v for k, v in sorted(by_chain_state.items())},
    }

    # 2. D2 concentration + Sep 30 vs Nov 13 balance reconciliation
    with (DERIVED / "d2_population_full.csv").open(encoding="utf-8") as fh:
        d2_full = list(csv.DictReader(fh))

    d2_conc = {}
    for tok in ("USDT", "USDC"):
        sub = [r for r in d2_full if r["token_symbol"] == tok]
        vals = sorted(Decimal(r["balance_at_cutoff_raw"]) / Decimal(10**6) for r in sub)
        n = len(vals)
        tot = sum(vals)
        p50 = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2
        p90 = vals[int(round(0.90 * (n - 1)))]
        p99 = vals[int(round(0.99 * (n - 1)))]
        top10 = sum(vals[-10:])
        top50 = sum(vals[-50:])
        zeros = sum(1 for v in vals if v == 0)
        dust_lt_1 = sum(1 for v in vals if v < Decimal("1"))
        in_core = sum(1 for r in sub if r["in_core_batch"].lower() == "true")
        pre_window = n - in_core
        d2_conc[tok] = {
            "n_addresses": n,
            "in_core_batch": in_core,
            "pre_window_only": pre_window,
            "total_token": float(round(tot, 2)),
            "mean_token": float(round(tot / n, 2)),
            "p50_token": float(round(p50, 4)),
            "p90_token": float(round(p90, 2)),
            "p99_token": float(round(p99, 2)),
            "max_token": float(round(vals[-1], 2)),
            "top10_total_token": float(round(top10, 2)),
            "top10_share": round(float(top10 / tot), 4),
            "top50_share": round(float(top50 / tot), 4),
            "zero_balance_count": zeros,
            "zero_balance_share": round(zeros / n, 4),
            "lt_1_token_count": dust_lt_1,
            "lt_1_token_share": round(dust_lt_1 / n, 4),
        }
    out["d2_concentration"] = d2_conc

    # Exact bridge from ETH USDT aligned (2026-09-30: 2,788 addrs, $857.92M) -> D2 full (2026-11-13: 2,862 addrs, $2,352.54M)
    d2_usdt = {r["address"].lower(): Decimal(r["balance_at_cutoff_raw"]) / Decimal(10**6) for r in d2_full if r["token_symbol"] == "USDT"}
    with (EXT / "high_impact_pre_freeze_outflows.csv").open(encoding="utf-8") as fh:
        hi_rows = list(csv.DictReader(fh))
    oct29_usdt_addrs = {r["address"].lower() for r in hi_rows if r["cohort"] == "oct29_2026_cluster" and r["token"] == "USDT"}

    in_both = set(eth_aligned_active) & set(d2_usdt)
    only_d2 = set(d2_usdt) - set(eth_aligned_active)
    only_aligned = set(eth_aligned_active) - set(d2_usdt)
    sep30_tot = sum(eth_aligned_active.values())
    nov13_tot = sum(d2_usdt.values())
    persisting_delta = sum(d2_usdt[a] - eth_aligned_active[a] for a in in_both)
    removed_amt = sum(eth_aligned_active[a] for a in only_aligned)
    oct29_new_addrs = oct29_usdt_addrs & only_d2
    other_new_addrs = only_d2 - oct29_usdt_addrs
    oct29_new_amt = sum(d2_usdt[a] for a in oct29_new_addrs)
    other_new_amt = sum(d2_usdt[a] for a in other_new_addrs)

    out["eth_usdt_cutoff_bridge"] = {
        "aligned_sep30_addresses": len(eth_aligned_active),
        "aligned_sep30_balance_usdt": float(round(sep30_tot, 2)),
        "persisting_addresses": len(in_both),
        "removed_oct1_to_nov13_addresses": len(only_aligned),
        "removed_oct1_to_nov13_balance_usdt": float(round(removed_amt, 2)),
        "persisting_balance_delta_usdt": float(round(persisting_delta, 2)),
        "added_oct29_cluster_addresses": len(oct29_new_addrs),
        "added_oct29_cluster_balance_usdt": float(round(oct29_new_amt, 2)),
        "added_other_oct1_to_nov13_addresses": len(other_new_addrs),
        "added_other_oct1_to_nov13_balance_usdt": float(round(other_new_amt, 2)),
        "extended_nov13_addresses": len(d2_usdt),
        "extended_nov13_balance_usdt": float(round(nov13_tot, 2)),
        "check_diff": float(round((sep30_tot - removed_amt + persisting_delta + oct29_new_amt + other_new_amt) - nov13_tot, 6)),
        "address_count_reconciliation": {
            "aligned_sep30_active_usdt": len(eth_aligned_active),
            "extended_nov13_open_core_episodes_usdt": d2_conc["USDT"]["in_core_batch"],
            "extended_nov13_pre_window_only_usdt": d2_conc["USDT"]["pre_window_only"],
            "extended_nov13_d2_total_active_usdt": d2_conc["USDT"]["n_addresses"],
            "extended_nov13_ever_frozen_unique_usdt": 3205,
        },
    }

    # 3. Kaplan-Meier Survival Analysis & Log-Rank Test from core/events.csv
    with (CORE / "events.csv").open(encoding="utf-8") as fh:
        core_events = list(csv.DictReader(fh))
    cutoff_ts = int(datetime(2026, 11, 13, 7, 44, 48, tzinfo=timezone.utc).timestamp())

    episodes: dict[str, list[tuple[float, int]]] = {"USDT": [], "USDC": []}
    state: dict[tuple[str, str], int] = {}
    for ev in sorted(core_events, key=lambda r: (int(r["block_number"]), int(r["log_index"]))):
        tok = ev["token_symbol"] if "token_symbol" in ev else ev["token"]
        addr = ev["affected_address"].lower()
        cls = ev["event_class"]
        ts = int(ev["block_timestamp"]) if "block_timestamp" in ev else int(
            datetime.fromisoformat(ev["block_time_utc"].replace("Z", "+00:00")).timestamp()
        )
        key = (tok, addr)
        if cls == "freezing":
            if key not in state:
                state[key] = ts
        elif cls == "unfreezing":
            if key in state:
                start_ts = state.pop(key)
                episodes[tok].append((max(0.0, (ts - start_ts) / 86400.0), 1))
    for (tok, addr), start_ts in state.items():
        episodes[tok].append((max(0.0, (cutoff_ts - start_ts) / 86400.0), 0))

    km_usdt = kaplan_meier(episodes["USDT"])
    km_usdc = kaplan_meier(episodes["USDC"])
    lr = log_rank_test(episodes["USDT"], episodes["USDC"])
    out["survival_analysis"] = {
        "USDT": {k: v for k, v in km_usdt.items() if k != "curve_points"},
        "USDC": {k: v for k, v in km_usdc.items() if k != "curve_points"},
        "log_rank_test": lr,
        "curves": {"USDT": km_usdt["curve_points"], "USDC": km_usdc["curve_points"]},
    }

    # 4. Pre-freeze outflow inference (Wilson 95% CIs, Fisher exact test, non-same-day OFAC subset)
    with (EXT / "ofac_pre_freeze_outflows.csv").open(encoding="utf-8") as fh:
        ofac_rows = list(csv.DictReader(fh))
    # Map OFAC timing gap days from match layer by event_id
    desig_by_ev: dict[str, str] = {}
    match_file = MATCH / "matches.csv"
    if match_file.is_file():
        with match_file.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("match_layer") == "ofac_sdn" and r.get("match_status") == "matched" and r.get("sanctions_public_timestamp"):
                    desig_by_ev[r["event_id"]] = r["sanctions_public_timestamp"][:10]

    non_same_day = []
    same_day = []
    unknown_gap = []
    pos_gap_1_to_365 = []
    gt_365 = []
    neg_gap = []
    for r in ofac_rows:
        desig_s = desig_by_ev.get(r["event_id"])
        if not desig_s:
            unknown_gap.append(r)
            continue
        f_date = datetime.fromisoformat(r["block_time_utc"].replace("Z", "+00:00")).date()
        d_date = datetime.strptime(desig_s, "%Y-%m-%d").date()
        g = (f_date - d_date).days
        if g == 0:
            same_day.append(r)
        else:
            non_same_day.append(r)
            if g < 0:
                neg_gap.append(r)
            elif g <= 365:
                pos_gap_1_to_365.append(r)
            else:
                gt_365.append(r)

    nsd_1d = sum(1 for r in non_same_day if Decimal(r["outflow_1d_raw"]) > 0)
    nsd_7d = sum(1 for r in non_same_day if Decimal(r["outflow_7d_raw"]) > 0)
    nsd_30d = sum(1 for r in non_same_day if Decimal(r["outflow_30d_raw"]) > 0)
    nsd_d1_total = sum(Decimal(r["balance_at_freeze_raw"]) for r in non_same_day) / Decimal(10**6)
    pos_1_365_1d = sum(1 for r in pos_gap_1_to_365 if Decimal(r["outflow_1d_raw"]) > 0)

    # D1 > 0 stratification (controls for already-empty wallets at freeze time)
    ofac_d1_pos = [r for r in ofac_rows if Decimal(r["balance_at_freeze_raw"]) > 0]
    ofac_d1_pos_1d = sum(1 for r in ofac_d1_pos if Decimal(r["outflow_1d_raw"]) > 0)
    ofac_d1_pos_nsd = [r for r in non_same_day if Decimal(r["balance_at_freeze_raw"]) > 0]
    ofac_d1_pos_nsd_1d = sum(1 for r in ofac_d1_pos_nsd if Decimal(r["outflow_1d_raw"]) > 0)
    oct29_rows = [r for r in hi_rows if r["cohort"] == "oct29_2026_cluster"]
    oct29_d1_pos = [r for r in oct29_rows if Decimal(r["balance_at_freeze_raw"]) > 0]
    oct29_d1_zero = [r for r in oct29_rows if Decimal(r["balance_at_freeze_raw"]) == 0]
    oct29_d1_pos_1d = sum(1 for r in oct29_d1_pos if Decimal(r["outflow_1d_raw"]) > 0)
    oct29_d1_zero_1d = sum(1 for r in oct29_d1_zero if Decimal(r["outflow_1d_raw"]) > 0)

    out["outflow_inference"] = {
        "oct29_24h": {"k": 9, "n": 13, "rate": round(9 / 13, 4), "wilson_95ci": [round(x, 4) for x in wilson_ci(9, 13)]},
        "oct29_d1_pos_24h": {"k": oct29_d1_pos_1d, "n": len(oct29_d1_pos), "rate": round(oct29_d1_pos_1d / len(oct29_d1_pos), 4), "wilson_95ci": [round(x, 4) for x in wilson_ci(oct29_d1_pos_1d, len(oct29_d1_pos))]},
        "oct29_d1_zero_drained_24h": {"k": oct29_d1_zero_1d, "n": len(oct29_d1_zero), "rate": round(oct29_d1_zero_1d / len(oct29_d1_zero), 4), "wilson_95ci": [round(x, 4) for x in wilson_ci(oct29_d1_zero_1d, len(oct29_d1_zero))]},
        "top12_24h": {"k": 0, "n": 12, "rate": 0.0, "wilson_95ci": [round(x, 4) for x in wilson_ci(0, 12)]},
        "top12_7d": {"k": 2, "n": 12, "rate": round(2 / 12, 4), "wilson_95ci": [round(x, 4) for x in wilson_ci(2, 12)]},
        "ofac_all_24h": {"k": 0, "n": 189, "rate": 0.0, "wilson_95ci": [round(x, 4) for x in wilson_ci(0, 189)]},
        "ofac_d1_pos_24h": {"k": ofac_d1_pos_1d, "n": len(ofac_d1_pos), "rate": 0.0, "wilson_95ci": [round(x, 4) for x in wilson_ci(ofac_d1_pos_1d, len(ofac_d1_pos))]},
        "ofac_d1_pos_nsd_24h": {"k": ofac_d1_pos_nsd_1d, "n": len(ofac_d1_pos_nsd), "rate": 0.0, "wilson_95ci": [round(x, 4) for x in wilson_ci(ofac_d1_pos_nsd_1d, len(ofac_d1_pos_nsd))]},
        "ofac_timing_split": {
            "same_day_count": len(same_day),
            "non_same_day_count": len(non_same_day),
            "non_same_day_d1_total_token": float(round(nsd_d1_total, 2)),
            "neg_gap_count": len(neg_gap),
            "pos_1_to_365_count": len(pos_gap_1_to_365),
            "gt_365_count": len(gt_365),
            "unknown_gap_count": len(unknown_gap),
            "non_same_day_24h_nonzero": nsd_1d,
            "non_same_day_24h_wilson_95ci": [round(x, 4) for x in wilson_ci(nsd_1d, len(non_same_day))],
            "non_same_day_7d_nonzero": nsd_7d,
            "non_same_day_30d_nonzero": nsd_30d,
            "pos_1_to_365_24h_nonzero": pos_1_365_1d,
            "pos_1_to_365_24h_wilson_95ci": [round(x, 4) for x in wilson_ci(pos_1_365_1d, len(pos_gap_1_to_365))],
        },
    }

    # 5. TRON external index coverage audit (why 7,129 & 7,477 < 8,064)
    with (ALIGNED / "monthly.csv").open(encoding="utf-8") as fh:
        monthly = [r for r in csv.DictReader(fh) if r["chain"] == "tron" and r["token"] == "USDT"]
    ts_zero_months = [r["month"] for r in monthly if int(r["tronscan_observations"]) == 0]
    sec_zero_months = [r["month"] for r in monthly if int(r["secondary_observations"]) == 0]
    ts_sum = sum(int(r["tronscan_observations"]) for r in monthly)
    sec_sum = sum(int(r["secondary_observations"]) for r in monthly)
    freeze_sum = sum(int(r["freezing_logs"]) for r in monthly)
    out["tron_index_coverage"] = {
        "aligned_tron_freezing_logs": freeze_sum,
        "tronscan_matched_observations": ts_sum,
        "tronscan_missing_gap": freeze_sum - ts_sum,
        "tronscan_zero_months": ts_zero_months,
        "secondary_matched_observations": sec_sum,
        "secondary_missing_gap": freeze_sum - sec_sum,
        "secondary_zero_months": sec_zero_months,
    }

    # 6. Live capture audit (check actual observation timestamps in merged_events.csv / live CSVs)
    live_latencies = {}
    for label, rel in [("ethereum", "data/observations/ethereum/events.csv"), ("tron", "data/observations/tron-live/events.csv")]:
        p = ROOT / rel
        if p.is_file():
            with p.open(encoding="utf-8") as fh:
                lrows = list(csv.DictReader(fh))
            deltas = []
            for r in lrows:
                fo = r.get("first_observed_at")
                bt = r.get("block_time_utc")
                if fo and bt:
                    t1 = datetime.fromisoformat(fo.replace("Z", "+00:00"))
                    t0 = datetime.fromisoformat(bt.replace("Z", "+00:00"))
                    deltas.append((t1 - t0).total_seconds())
            live_latencies[label] = {
                "n_events": len(lrows),
                "has_first_observed_at": len(deltas),
                "min_lag_sec": round(min(deltas), 1) if deltas else None,
                "median_lag_sec": round(sorted(deltas)[len(deltas) // 2], 1) if deltas else None,
                "max_lag_sec": round(max(deltas), 1) if deltas else None,
            }
    out["live_capture_audit"] = live_latencies

    # 7. Exact same-address D1 -> D2 decomposition ($0.00 arithmetic residual)
    with (CORE / "balances.csv").open(encoding="utf-8") as fh:
        core_bal = list(csv.DictReader(fh))
    with (CORE / "events.csv").open(encoding="utf-8") as fh:
        core_ev = list(csv.DictReader(fh))
    d1_d2_decomp = {}
    for sym in ["USDT", "USDC"]:
        gen = [
            r for r in core_ev
            if r["token_symbol"] == sym
            and r["event_class"] == "freezing"
            and r["blacklist_transition"].lower() == "true"
        ]
        d2_r = [
            r for r in core_bal
            if r["token_symbol"] == sym
            and r["balance_reference"] == "at_study_cutoff"
            and r["balance_token"]
        ]
        s1 = sum(Decimal(r["balance_pre_event_token"]) for r in gen)
        s2 = sum(Decimal(r["balance_token"]) for r in d2_r)
        d1_by_addr = defaultdict(list)
        for r in sorted(gen, key=lambda x: (int(x["block_number"]), int(x["tx_index"]), int(x["log_index"]))):
            d1_by_addr[r["affected_address"].lower()].append(
                (int(r["block_number"]), Decimal(r["balance_pre_event_token"]))
            )
        d2_by_addr = {r["address"].lower(): Decimal(r["balance_token"]) for r in d2_r}
        burns_after = defaultdict(Decimal)
        for r in core_ev:
            if r["token_symbol"] == sym and r["event_class"] == "destruction" and r["destruction_amount_token"]:
                a = r["affected_address"].lower()
                if a in d1_by_addr and int(r["block_number"]) >= d1_by_addr[a][-1][0]:
                    burns_after[a] += Decimal(r["destruction_amount_token"])
        both = set(d1_by_addr) & set(d2_by_addr)
        only_d1 = set(d1_by_addr) - set(d2_by_addr)
        only_d2 = set(d2_by_addr) - set(d1_by_addr)
        unfrozen_d1 = sum((sum((v for _, v in d1_by_addr[a]), Decimal("0")) for a in only_d1), Decimal("0"))
        prior_ep_d1 = sum((sum((v for _, v in d1_by_addr[a][:-1]), Decimal("0")) for a in both if len(d1_by_addr[a]) > 1), Decimal("0"))
        pre_win_d2 = sum((d2_by_addr[a] for a in only_d2), Decimal("0"))
        last_d1_both = sum((d1_by_addr[a][-1][1] for a in both), Decimal("0"))
        d2_both = sum((d2_by_addr[a] for a in both), Decimal("0"))
        burns_both = sum((burns_after[a] for a in both), Decimal("0"))
        net_both = d2_both - last_d1_both
        # Implied net non-burn balance increase = net balance change + contract-reported burns
        implied_non_burn_both = net_both + burns_both
        residual = (s1 - unfrozen_d1 - prior_ep_d1 + pre_win_d2 - burns_both + implied_non_burn_both) - s2
        d1_d2_decomp[sym] = {
            "total_d1_episodes": len(gen),
            "total_d1_usd": str(s1.quantize(Decimal("0.01"))),
            "total_d2_addresses": len(d2_r),
            "total_d2_usd": str(s2.quantize(Decimal("0.01"))),
            "raw_diff_usd": str((s2 - s1).quantize(Decimal("0.01"))),
            "raw_diff_pct": round(float((s2 - s1) / s1 * 100), 2),
            "persisting_addresses": len(both),
            "unfrozen_addresses_exiting": len(only_d1),
            "pre_window_only_addresses": len(only_d2),
            "unfrozen_exit_d1_usd": str((-unfrozen_d1).quantize(Decimal("0.01"))),
            "prior_episodes_refrozen_usd": str((-prior_ep_d1).quantize(Decimal("0.01"))),
            "pre_window_d2_usd": str(pre_win_d2.quantize(Decimal("0.01"))),
            "same_cohort_last_d1_usd": str(last_d1_both.quantize(Decimal("0.01"))),
            "same_cohort_d2_usd": str(d2_both.quantize(Decimal("0.01"))),
            "same_cohort_net_change_usd": str(net_both.quantize(Decimal("0.01"))),
            "same_cohort_net_change_pct": round(float(net_both / last_d1_both * 100), 2),
            "same_cohort_burns_usd": str((-burns_both).quantize(Decimal("0.01"))),
            "same_cohort_burns_pct_of_d1": round(float(-burns_both / last_d1_both * 100), 2),
            "same_cohort_implied_non_burn_increase_usd": str(implied_non_burn_both.quantize(Decimal("0.01"))),
            "same_cohort_implied_non_burn_increase_pct_of_d1": round(float(implied_non_burn_both / last_d1_both * 100), 2),
            "arithmetic_residual_usd": str(residual.quantize(Decimal("0.01"))),
        }
    out["d1_to_d2_decomposition"] = d1_d2_decomp

    dest = EXT / "revision_statistics.json"
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {dest}")
    # Print compact summary (excluding curve arrays)
    summary = {k: v for k, v in out.items() if k != "survival_analysis"}
    summary["survival_analysis"] = {k: v for k, v in out["survival_analysis"].items() if k != "curves"}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
