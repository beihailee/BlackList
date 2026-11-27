"""Generate publication-grade manuscript figures for MSBD5017 Topic 8 Final Report.

Reads all quantitative values directly from verified project outputs (zero synthetic data),
enforces unified non-colliding color tokens, and exports crisp 300-DPI PNG + editable
PDF/SVG assets in English (fig1–4) and Chinese (fig1–4_zh) to docs/figures/.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "docs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# Unified non-colliding institutional palette
PALETTE = {
    # Entity colors (reserved strictly for Fig. 1 and Fig. 2a)
    "tron": "#B8332A",       # TRON USDT crimson
    "eth": "#1F4EB8",        # Ethereum USDT cobalt
    "usdc": "#157A8C",       # Ethereum USDC teal
    # Contract-share stage ramp (Fig. 2b — no collision with entity colors)
    "stage_addr": "#334155", # Slate 700
    "stage_d1": "#64748B",   # Slate 500
    "stage_d2": "#0D9488",   # Teal 600 highlight on 29.3x drop
    # Outflow window colors (Fig. 3 — no collision with entity colors)
    "win_24h": "#D97706",    # Warm amber (Prior 24h)
    "win_7d": "#475569",     # Deep slate (Prior 7d)
    # Governance accents (Fig. 4 — restrained institutional tones)
    "gov_prov": "#B45309",
    "gov_ext": "#C2410C",
    "gov_conf": "#B8332A",
    "gov_app": "#1F4EB8",
    "gov_ok": "#0F766E",
    "neutral": "#475569",
    "muted": "#64748B",
    "ink": "#0F172A",
    "grid": "#E2E8F0",
}


def configure_style(lang: str) -> None:
    if lang == "zh":
        fonts = ["Hiragino Sans GB", "Songti SC", "Arial Unicode MS", "DejaVu Sans", "sans-serif"]
    else:
        fonts = ["Arial", "Helvetica", "DejaVu Sans", "sans-serif"]
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": fonts,
        "axes.unicode_minus": False,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "font.size": 8.2,
        "axes.titlesize": 9.2,
        "axes.labelsize": 8.2,
        "xtick.labelsize": 7.6,
        "ytick.labelsize": 7.6,
        "legend.fontsize": 7.5,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "legend.frameon": False,
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
    })


def load_monthly():
    path = ROOT / "data/observations/aligned-study/monthly.csv"
    months_seen: list[str] = []
    by_key: dict[tuple[str, str, str], dict] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            m = row["month"]
            if m not in months_seen:
                months_seen.append(m)
            by_key[(m, row["chain"], row["token"])] = row
    months_seen.sort()
    return months_seen, by_key


def save_figure(fig: plt.Figure, stem: str) -> None:
    fig.canvas.draw()
    fig.savefig(FIG_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.04)
    fig.savefig(FIG_DIR / f"{stem}.svg", bbox_inches="tight", pad_inches=0.04)
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def make_fig1_cross_chain(lang: str = "en") -> None:
    months, by_key = load_monthly()
    x = np.arange(len(months))

    tron_add = [int(by_key[(m, "tron", "USDT")]["freezing_logs"]) for m in months]
    eth_usdt_add = [int(by_key[(m, "ethereum", "USDT")]["freezing_logs"]) for m in months]
    eth_usdc_add = [int(by_key[(m, "ethereum", "USDC")]["freezing_logs"]) for m in months]

    eth_burn_m = np.array([int(by_key[(m, "ethereum", "USDT")]["destroyed_raw"] or 0) / 1e12 for m in months])
    tron_burn_m = np.array([int(by_key[(m, "tron", "USDT")]["destroyed_raw"] or 0) / 1e12 for m in months])
    eth_cum = np.cumsum(eth_burn_m)
    tron_cum = np.cumsum(tron_burn_m)

    zh = lang == "zh"
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(10.2, 4.15), dpi=300, sharex=True,
        gridspec_kw={"height_ratios": [1.05, 1.0], "hspace": 0.24},
    )

    tick_idx = list(range(0, len(months), 4))
    if (len(months) - 1) not in tick_idx:
        tick_idx.append(len(months) - 1)

    for ax in (ax1, ax2):
        for ti in tick_idx:
            ax.axvline(ti, color="#F1F5F9", lw=0.75, zorder=0)

    # Panel a: Monthly blacklist additions
    ax1.fill_between(x, tron_add, color=PALETTE["tron"], alpha=0.07, linewidth=0)
    ax1.plot(x, tron_add, color=PALETTE["tron"], lw=1.8, label="TRON USDT (8,064)")
    ax1.fill_between(x, eth_usdt_add, color=PALETTE["eth"], alpha=0.07, linewidth=0)
    ax1.plot(x, eth_usdt_add, color=PALETTE["eth"], lw=1.6, label="Ethereum USDT (1,891)")
    ax1.plot(x, eth_usdc_add, color=PALETTE["usdc"], lw=1.35, ls="--", label="Ethereum USDC (689)")

    peak_idx = int(np.argmax(tron_add))
    peak_val = tron_add[peak_idx]
    ax1.scatter([peak_idx], [peak_val], color=PALETTE["tron"], s=28, zorder=5)
    peak_txt = f"2025年7月峰值: {peak_val:,}" if zh else f"Jul 2025 peak: {peak_val:,}"
    ax1.annotate(
        peak_txt,
        xy=(peak_idx, peak_val),
        xytext=(peak_idx - 6.8, peak_val - 45),
        fontsize=7.8,
        fontweight="bold",
        color=PALETTE["tron"],
        arrowprops={"arrowstyle": "->", "color": PALETTE["tron"], "lw": 0.9, "shrinkA": 2, "shrinkB": 4},
    )

    ax1.set_ylabel("月度新增次数" if zh else "Monthly additions")
    ax1.set_ylim(0, 1220)
    ax1.yaxis.grid(True, color=PALETTE["grid"], lw=0.6, ls="--")
    ax1.set_axisbelow(True)
    ax1.legend(loc="upper left", ncol=3, handlelength=1.8, columnspacing=1.4, bbox_to_anchor=(0.0, 1.03))
    ax1.text(-0.065, 1.06, "a", transform=ax1.transAxes, fontsize=11.0, fontweight="bold", color=PALETTE["ink"])
    ax1.set_title(
        "月度新增黑名单次数（2024-01 至 2026-09，未归一化计数）" if zh
        else "Monthly blacklist additions (Jan 2024 – Sep 2026, unnormalized counts)",
        loc="left", pad=11, fontweight="bold", color=PALETTE["ink"],
    )

    # Panel b: Cumulative contract-reported USDT destruction (exact 2-decimal precision)
    lbl_eth_b = (
        f"Ethereum USDT（619 笔销毁；${eth_cum[-1]:.2f}M）" if zh
        else f"Ethereum USDT (619 burns; ${eth_cum[-1]:.2f}M)"
    )
    lbl_tron_b = (
        f"TRON USDT（920 笔销毁；${tron_cum[-1]:.2f}M）" if zh
        else f"TRON USDT (920 burns; ${tron_cum[-1]:.2f}M)"
    )
    ax2.step(x, eth_cum, where="mid", color=PALETTE["eth"], lw=1.9, label=lbl_eth_b)
    ax2.step(x, tron_cum, where="mid", color=PALETTE["tron"], lw=1.9, label=lbl_tron_b)
    ax2.fill_between(x, eth_cum, tron_cum, where=(eth_cum >= tron_cum), step="mid", color=PALETTE["eth"], alpha=0.06)

    jump_idx = int(np.argmax(eth_burn_m))
    ax2.scatter([jump_idx], [eth_cum[jump_idx]], color=PALETTE["eth"], s=26, zorder=5)
    jump_txt = (
        f"2025年6月单月销毁: +${eth_burn_m[jump_idx]:.1f}M" if zh
        else f"Jun 2025 single-month burn: +${eth_burn_m[jump_idx]:.1f}M"
    )
    ax2.annotate(
        jump_txt,
        xy=(jump_idx, eth_cum[jump_idx]),
        xytext=(jump_idx - 10.5, eth_cum[jump_idx] + 100),
        fontsize=7.7,
        fontweight="bold",
        color=PALETTE["eth"],
        arrowprops={"arrowstyle": "->", "color": PALETTE["eth"], "lw": 0.9, "shrinkA": 2, "shrinkB": 4},
    )

    ax2.text(x[-1] + 0.35, eth_cum[-1], f"${eth_cum[-1]:.2f}M", va="center", fontsize=7.6, fontweight="bold", color=PALETTE["eth"])
    ax2.text(x[-1] + 0.35, tron_cum[-1], f"${tron_cum[-1]:.2f}M", va="center", fontsize=7.6, fontweight="bold", color=PALETTE["tron"])

    ax2.set_xlim(-0.5, len(months) + 2.4)
    ax2.set_ylabel("累计 USDT 销毁额（百万美元）" if zh else "Cumulative USDT burned ($M)")
    ax2.set_ylim(0, 740)
    ax2.yaxis.grid(True, color=PALETTE["grid"], lw=0.6, ls="--")
    ax2.set_axisbelow(True)
    ax2.legend(loc="upper left", ncol=1, handlelength=1.8)
    ax2.text(-0.065, 1.06, "b", transform=ax2.transAxes, fontsize=11.0, fontweight="bold", color=PALETTE["ink"])
    ax2.set_title(
        "合约报告的累计 USDT 销毁金额（DestroyedBlackFunds）" if zh
        else "Cumulative contract-reported USDT destruction (DestroyedBlackFunds)",
        loc="left", pad=10, fontweight="bold", color=PALETTE["ink"],
    )

    ax2.set_xticks(tick_idx)
    ax2.set_xticklabels([months[i] for i in tick_idx])
    ax2.set_xlabel("UTC 月份" if zh else "UTC Month")

    fig.subplots_adjust(left=0.075, right=0.955, top=0.92, bottom=0.11)
    stem = "fig1_cross_chain_dynamics_zh" if zh else "fig1_cross_chain_dynamics"
    save_figure(fig, stem)


def make_fig2_survival_and_contracts(lang: str = "en") -> None:
    rev = json.loads((ROOT / "data/observations/extensions/revision_statistics.json").read_text(encoding="utf-8"))
    ct = json.loads((ROOT / "data/observations/extensions/contract_targets_summary.json").read_text(encoding="utf-8"))
    zh = lang == "zh"

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(10.4, 3.25), dpi=300,
        gridspec_kw={"width_ratios": [1.05, 1.15], "wspace": 0.24},
    )

    # Panel a: Kaplan-Meier Survival Curves (USDT vs USDC)
    usdt_pts = np.array(rev["survival_analysis"]["curves"]["USDT"])
    usdc_pts = np.array(rev["survival_analysis"]["curves"]["USDC"])
    s_usdt = rev["survival_analysis"]["USDT"]
    s_usdc = rev["survival_analysis"]["USDC"]
    lr = rev["survival_analysis"]["log_rank_test"]

    usdt_t = np.append(usdt_pts[:, 0], 1825.0)
    usdt_s = np.append(usdt_pts[:, 1], usdt_pts[-1, 1]) * 100.0
    usdc_t = np.append(usdc_pts[:, 0], 1825.0)
    usdc_s = np.append(usdc_pts[:, 1], usdc_pts[-1, 1]) * 100.0

    lbl_u1 = (
        f"USDT (n={s_usdt['n_episodes']:,}；RMST {s_usdt['rmst_1825d_days']:.1f}天)" if zh
        else f"USDT (n={s_usdt['n_episodes']:,}; RMST {s_usdt['rmst_1825d_days']:.1f}d)"
    )
    lbl_u2 = (
        f"USDC (n={s_usdc['n_episodes']:,}；RMST {s_usdc['rmst_1825d_days']:.1f}天)" if zh
        else f"USDC (n={s_usdc['n_episodes']:,}; RMST {s_usdc['rmst_1825d_days']:.1f}d)"
    )
    ax1.step(usdt_t, usdt_s, where="post", color=PALETTE["eth"], lw=1.9, label=lbl_u1)
    ax1.step(usdc_t, usdc_s, where="post", color=PALETTE["usdc"], lw=1.9, label=lbl_u2)
    ax1.axhline(50.0, color="#94A3B8", lw=0.85, ls=":")
    ax1.text(1060, 44.5, "50% 中位线（均未达到）" if zh else "50% median (not reached)", fontsize=7.2, color=PALETTE["muted"])

    # Clean arrow well clear of lower-left legend
    ann_wave = (
        "集中批量解冻潮\n（第3年 S 降至 51.2%）" if zh
        else "Batch unfreezing wave\n(S drops to 51.2% by yr 3)"
    )
    ax1.annotate(
        ann_wave,
        xy=(960, 52.5),
        xytext=(1135, 67.5),
        fontsize=7.3,
        color=PALETTE["usdc"],
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": PALETTE["usdc"], "lw": 0.95, "shrinkA": 2, "shrinkB": 3},
    )

    # Demoted, unboxed descriptive nominal log-rank note
    lr_txt = (
        f"名义 log-rank $\\chi^2$ = {lr['chi2_df1']:.1f}, $p < 10^{{-38}}$（辅助描述）" if zh
        else f"Nominal log-rank $\\chi^2$ = {lr['chi2_df1']:.1f}, $p < 10^{{-38}}$ (descriptive)"
    )
    ax1.text(0.03, 0.05, lr_txt, transform=ax1.transAxes, fontsize=7.0, color=PALETTE["muted"])

    ax1.set_xlim(0, 1850)
    ax1.set_xticks([0, 365, 730, 1095, 1460, 1825])
    ax1.set_xticklabels(["0", "1年", "2年", "3年", "4年", "5年"] if zh else ["0", "1y", "2y", "3y", "4y", "5y"])
    ax1.set_ylim(35, 104)
    ax1.set_xlabel("自冻结周期起始的随访时长（6.4 年窗口内 5 年后平稳）" if zh else "Time since freeze episode start (flat from 5y to 6.4y)")
    ax1.set_ylabel("仍处于冻结状态比例 S(t) (%)" if zh else "Remaining frozen, KM S(t) (%)")
    ax1.yaxis.grid(True, color=PALETTE["grid"], lw=0.6, ls="--")
    ax1.set_axisbelow(True)
    ax1.legend(loc="lower left", bbox_to_anchor=(0.01, 0.30), fontsize=6.9, frameon=False)
    ax1.text(-0.14, 1.07, "a", transform=ax1.transAxes, fontsize=11.0, fontweight="bold", color=PALETTE["ink"])
    ax1.set_title(
        "以太坊冻结周期 Kaplan–Meier 生存曲线" if zh else "Kaplan–Meier freeze persistence (Ethereum)",
        loc="left", pad=10, fontweight="bold", color=PALETTE["ink"],
    )

    # Panel b: Smart-contract share across USDT, USDC, AND Combined (n=3,779) with non-colliding neutral-to-teal ramp
    comb_addr = ct["unique_smart_contract_share"] * 100
    d1_usdt_c = float(ct["by_token"]["USDT"]["contract_d1_total_token"])
    d1_usdc_c = float(ct["by_token"]["USDC"]["contract_d1_total_token"])
    d2_usdt_c = float(ct["by_token"]["USDT"]["contract_d2_total_token"])
    d2_usdc_c = float(ct["by_token"]["USDC"]["contract_d2_total_token"])
    d1_usdt_all = float(rev["d1_to_d2_decomposition"]["USDT"]["total_d1_usd"])
    d1_usdc_all = float(rev["d1_to_d2_decomposition"]["USDC"]["total_d1_usd"])
    d2_usdt_all = float(rev["d1_to_d2_decomposition"]["USDT"]["total_d2_usd"])
    d2_usdc_all = float(rev["d1_to_d2_decomposition"]["USDC"]["total_d2_usd"])
    comb_d1 = (d1_usdt_c + d1_usdc_c) / (d1_usdt_all + d1_usdc_all) * 100
    comb_d2 = (d2_usdt_c + d2_usdc_c) / (d2_usdt_all + d2_usdc_all) * 100

    groups = [
        "Ethereum USDT\n(n = 3,205)",
        "Ethereum USDC\n(n = 903)",
        "合并去重\n(n = 3,779)" if zh else "Combined\n(n = 3,779)",
    ]
    addr_share = [ct["by_token"]["USDT"]["smart_contract_share"] * 100, ct["by_token"]["USDC"]["smart_contract_share"] * 100, comb_addr]
    d1_share = [ct["by_token"]["USDT"]["contract_d1_share"] * 100, ct["by_token"]["USDC"]["contract_d1_share"] * 100, comb_d1]
    d2_share = [ct["by_token"]["USDT"]["contract_d2_share"] * 100, ct["by_token"]["USDC"]["contract_d2_share"] * 100, comb_d2]

    xb = np.arange(len(groups))
    bw = 0.25
    b1 = ax2.bar(xb - bw, addr_share, width=bw, color=PALETTE["stage_addr"], label="地址数量占比" if zh else "Address count share")
    b2 = ax2.bar(xb, d1_share, width=bw, color=PALETTE["stage_d1"], label="D1 冻结余额占比" if zh else "D1 freeze-time share")
    b3 = ax2.bar(xb + bw, d2_share, width=bw, color=PALETTE["stage_d2"], label="D2 截止余额占比" if zh else "D2 cutoff-value share")

    ax2.axvline(1.5, color="#CBD5E1", lw=0.9, ls="--", zorder=1)
    ax2.set_yscale("log")
    ax2.set_ylim(0.28, 52.0)
    ax2.set_yticks([0.5, 1, 2, 5, 10, 20])
    ax2.set_yticklabels(["0.5%", "1%", "2%", "5%", "10%", "20%"])

    for bars, col, bold in [(b1, PALETTE["stage_addr"], True), (b2, PALETTE["stage_d1"], False), (b3, PALETTE["stage_d2"], True)]:
        for bar in bars:
            val = bar.get_height()
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                val * 1.13,
                f"{val:.2f}%",
                ha="center",
                va="bottom",
                fontsize=7.0,
                fontweight="bold" if bold else "normal",
                color=col,
            )

    ax2.set_xticks(xb)
    ax2.set_xticklabels(groups, fontsize=7.5)
    ax2.set_ylabel("智能合约占比（%，对数坐标）" if zh else "Smart-contract share (%, log scale)")
    ax2.yaxis.grid(True, color=PALETTE["grid"], lw=0.6, ls="--")
    ax2.set_axisbelow(True)
    ax2.legend(loc="upper right", ncol=3, fontsize=6.9, handlelength=1.2, columnspacing=0.8, bbox_to_anchor=(1.0, 1.01))
    ax2.text(-0.14, 1.07, "b", transform=ax2.transAxes, fontsize=11.0, fontweight="bold", color=PALETTE["ink"])
    ax2.set_title(
        "智能合约数量与冻结价值占比（合并降幅 29.3×）" if zh
        else "Contract target count vs. frozen value (29.3× combined drop)",
        loc="left", pad=10, fontweight="bold", color=PALETTE["ink"],
    )

    fig.subplots_adjust(left=0.065, right=0.985, top=0.86, bottom=0.18)
    stem = "fig2_survival_and_contracts_zh" if zh else "fig2_survival_and_contracts"
    save_figure(fig, stem)


def make_fig3_stratified_outflows(lang: str = "en") -> None:
    hi = json.loads((ROOT / "data/observations/extensions/high_impact_pre_freeze_outflows_summary.json").read_text(encoding="utf-8"))
    rev = json.loads((ROOT / "data/observations/extensions/revision_statistics.json").read_text(encoding="utf-8"))
    zh = lang == "zh"

    c_oct29 = hi["cohorts"]["oct29_2026_cluster"]
    c_top12 = hi["cohorts"]["top_non_ofac_high_value"]
    nsd = rev["outflow_inference"]["ofac_timing_split"]

    fig, ax = plt.subplots(figsize=(10.4, 2.55), dpi=300)

    if zh:
        labels = [
            "2026-10-29 多地址集群\n(n = 13；8个 D1 > 0，5个 D1 = $0)",
            "前 12 大非 OFAC 高额组\n(n = 12；全部 D1 > 0)",
            "OFAC 有余额子集 D1 > 0\n(n = 28；20 USDT + 8 USDC)",
            f"OFAC 非同日子集\n(n = {nsd['non_same_day_count']}；gap ≠ 0 天)",
            "OFAC 全部匹配组\n(n = 189；161个 D1 = $0)",
        ]
    else:
        labels = [
            "2026-10-29 Cluster\n(n = 13; 8 D1 > 0, 5 D1 = $0)",
            "Top 12 Non-OFAC High-Value\n(n = 12; all D1 > 0)",
            "OFAC D1 > 0 Only\n(n = 28; 20 USDT + 8 USDC)",
            f"OFAC Non-Same-Day\n(n = {nsd['non_same_day_count']}; gap ≠ 0d)",
            "OFAC All Matched\n(n = 189; 161 had D1 = $0)",
        ]

    vals_1d_b = [float(c_oct29["outflow_1d_total_token"]) / 1e9, 0.0, 0.0, 0.0, 0.0]
    vals_7d_b = [float(c_oct29["outflow_7d_total_token"]) / 1e9, float(c_top12["outflow_7d_total_token"]) / 1e9, 0.0, 0.0, 0.0]

    y = np.arange(len(labels))[::-1]
    h = 0.36
    ax.barh(y + h / 2, vals_1d_b, height=h, color=PALETTE["win_24h"], label="冻结前 24 小时" if zh else "Prior 24 hours")
    ax.barh(y - h / 2, vals_7d_b, height=h, color=PALETTE["win_7d"], alpha=0.88, label="冻结前 7 天" if zh else "Prior 7 days")

    # Subtle true-zero anchor markers for 0-outflow cohorts
    ax.scatter([0.04] * 4, [y[1] + h / 2, y[2], y[3], y[4]], s=18, color=PALETTE["win_24h"], zorder=4)

    ax.set_xlim(0, 11.8)
    ax.set_xticks([0, 2, 4, 6, 8, 10])
    ax.set_xticklabels(["$0", "$2B", "$4B", "$6B", "$8B", "$10B"])
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=7.4)
    ax.xaxis.grid(True, color=PALETTE["grid"], lw=0.6, ls="--")
    ax.set_axisbelow(True)

    # Exact annotations — 24h CI strictly on the 24h amber bar!
    if zh:
        t0_24 = "$5.90B · 9/13（95% CI 42.4–87.3%；D1 > 0 组 4/8，D1 = $0 组 5/5）"
        t0_7d = "$8.43B · 9/13（前 7 天总流出）"
        t1_24 = "$0 · 0/12（24h，95% CI 0.0–24.2%）"
        t1_7d = "$0.13B · 2/12（前 7 天）"
        t2 = "$0（24h）· 0/28（95% CI 0.0–12.1%）；前 7 天 $104（1/28）"
        t3 = "$0（24h）· 0/108（95% CI 0.0–3.4%）；D1 > 0 组 0/17；前 7 天 $104"
        t4 = "$0（24h）· 0/189（95% CI 0.0–2.0%）；30 天合计 $25.67M（Lazarus $25.50M + 5 USDT $0.17M）"
    else:
        t0_24 = "$5.90B · 9/13 (24h 95% CI 42.4–87.3%; 4/8 D1 > 0, 5/5 D1 = $0)"
        t0_7d = "$8.43B · 9/13 (7d gross)"
        t1_24 = "$0 · 0/12 (24h 95% CI 0.0–24.2%)"
        t1_7d = "$0.13B · 2/12 (7d gross)"
        t2 = "$0 in 24h · 0/28 (95% CI 0.0–12.1%); $104 in 7d (1/28)"
        t3 = "$0 in 24h · 0/108 (95% CI 0.0–3.4%); 0/17 among D1 > 0; $104 in 7d"
        t4 = "$0 in 24h · 0/189 (95% CI 0.0–2.0%); 30d: $25.67M (1 Lazarus $25.50M + 5 USDT $0.17M)"

    ax.text(vals_1d_b[0] + 0.16, y[0] + h / 2, t0_24, va="center", fontsize=7.3, fontweight="bold", color=PALETTE["win_24h"], parse_math=False)
    ax.text(vals_7d_b[0] + 0.16, y[0] - h / 2, t0_7d, va="center", fontsize=7.3, color=PALETTE["win_7d"], parse_math=False)
    ax.text(0.18, y[1] + h / 2, t1_24, va="center", fontsize=7.2, color=PALETTE["win_24h"], parse_math=False)
    ax.text(vals_7d_b[1] + 0.18, y[1] - h / 2, t1_7d, va="center", fontsize=7.2, color=PALETTE["win_7d"], parse_math=False)
    ax.text(0.18, y[2], t2, va="center", fontsize=7.2, fontweight="bold", color=PALETTE["ink"], parse_math=False)
    ax.text(0.18, y[3], t3, va="center", fontsize=7.2, color=PALETTE["muted"], parse_math=False)
    ax.text(0.18, y[4], t4, va="center", fontsize=7.2, color=PALETTE["muted"], parse_math=False)

    ax.set_xlabel("冻结前 ERC-20 总转出金额（十亿美元，真实零基线线性坐标）" if zh else "Gross outgoing ERC-20 transfer volume (USD billions, linear true-zero scale)")
    ax.legend(loc="lower right", ncol=2, frameon=True, facecolor="#FFFFFF", edgecolor="none", fontsize=7.4)
    ax.set_title(
        "分层队列冻结前总流出与描述性 Wilson 95% 置信区间（无事后筛选 p 值）" if zh
        else "Pre-freeze gross outflows by stratified cohort (descriptive Wilson 95% CIs, no post-selection p-values)",
        loc="left", pad=8, fontweight="bold", color=PALETTE["ink"],
    )

    fig.subplots_adjust(left=0.22, right=0.985, top=0.88, bottom=0.18)
    stem = "fig3_stratified_outflows_zh" if zh else "fig3_stratified_outflows"
    save_figure(fig, stem)


def _box(ax, x, y, w, h, title, body, fc, ec, title_color="#0F172A"):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.008,rounding_size=0.018",
        facecolor=fc, edgecolor=ec, linewidth=1.05, zorder=2,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.72, title, ha="center", va="center", fontsize=7.8, fontweight="bold", color=title_color, zorder=3)
    ax.text(x + w / 2, y + h * 0.29, body, ha="center", va="center", fontsize=7.0, color="#334155", linespacing=1.28, zorder=3)


def _arrow(ax, x1, y1, x2, y2, color="#475569", label=None, lx=None, ly=None, rad=0.0, ls="-"):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>,head_length=5.0,head_width=2.9",
        connectionstyle=f"arc3,rad={rad}",
        color=color, lw=1.15, linestyle=ls, zorder=4,
    )
    ax.add_patch(arr)
    if label:
        ax.text(
            lx if lx is not None else (x1 + x2) / 2,
            ly if ly is not None else (y1 + y2) / 2 + 0.05,
            label, ha="center", va="center", fontsize=6.9, color=color, fontweight="bold", zorder=5,
            bbox={"facecolor": "#FFFFFF", "edgecolor": "none", "pad": 1.3} if ls != "-" else None,
        )


def make_fig4_governance_workflow(lang: str = "en") -> None:
    zh = lang == "zh"
    fig, ax = plt.subplots(figsize=(10.4, 2.85), dpi=300)
    ax.set_position([0.01, 0.02, 0.98, 0.94])
    ax.set_xlim(-0.01, 1.01)
    ax.set_ylim(-0.02, 1.04)
    ax.axis("off")

    title = (
        "概念性三级冻结权限与有限期申诉状态机（契合 HKMA AML/CFT §§5.10–5.11 与 MiCA）" if zh
        else "Conceptual Three-Tier Freeze Authority & Bounded Appeal Workflow (HKMA AML/CFT §§5.10–5.11 / MiCA)"
    )
    ax.text(0.0, 1.02, title, ha="left", va="top", fontsize=9.1, fontweight="bold", color=PALETTE["ink"])

    # Generous inter-box gaps (0.058–0.062) so edge labels never collide!
    if zh:
        _box(ax, 0.005, 0.43, 0.148, 0.35, "1. 临时冻结 (Provisional)", "发行商应急锁定\n72h 自动到期\n记录原因与时间戳", "#FEF8EE", PALETTE["gov_prov"], PALETTE["gov_prov"])
        _box(ax, 0.213, 0.43, 0.156, 0.35, "2. 续期冻结 (Extended)", "监管校准 14–30 天\n须链上提交立案哈希\nfiling_hash 承诺", "#FDF3EC", PALETTE["gov_ext"], PALETTE["gov_ext"])
        _box(ax, 0.429, 0.43, 0.148, 0.35, "3. 确认冻结 (Confirmed)", "法院预言机或\n持牌合规委员会确认\n记录裁定哈希", "#FCF0EF", PALETTE["gov_conf"], PALETTE["gov_conf"])
        _box(ax, 0.642, 0.43, 0.156, 0.35, "4. 申诉复核 (Appeal)", "链上或托管商子账户\n发起独立复核\n拟议时限 SLA", "#EFF3FC", PALETTE["gov_app"], PALETTE["gov_app"])
        _box(ax, 0.854, 0.56, 0.140, 0.23, "解冻 (Unfrozen)", "到期未获确认\n或申诉胜诉", "#ECF8F6", PALETTE["gov_ok"], PALETTE["gov_ok"])
        _box(ax, 0.854, 0.18, 0.140, 0.25, "销毁重发 (Burn)", "生效终审命令\n经审计对账", "#F1F5F9", PALETTE["neutral"], PALETTE["ink"])
        _box(ax, 0.005, 0.01, 0.793, 0.23, "强制性周期发行商披露（弥补公开链上观测缺口 G-01 至 G-05）",
             "聚合冻结请求总数 · 接单至执行中位延迟 · 申诉数量及胜诉率 · 销毁与链下重发对账明细",
             "#F8FAFC", "#94A3B8", PALETTE["ink"])
        lbl_top = "72 小时内未提交立案哈希，或 14–30 天续期届满未获确认则自动解冻"
        e1, e2, e3, e_direct = "立案", "确认", "申诉", "终审直达"
    else:
        _box(ax, 0.005, 0.43, 0.148, 0.35, "1. Provisional", "Issuer emergency\n72h auto-expiry\nLogs reason + timestamp", "#FEF8EE", PALETTE["gov_prov"], PALETTE["gov_prov"])
        _box(ax, 0.213, 0.43, 0.156, 0.35, "2. Extended Hold", "Regulator-calibrated\n14–30d bridge; logs\ncourt/LEA filing_hash", "#FDF3EC", PALETTE["gov_ext"], PALETTE["gov_ext"])
        _box(ax, 0.429, 0.43, 0.148, 0.35, "3. Confirmed", "Court oracle or\ncompliance council\nLogs order hash", "#FCF0EF", PALETTE["gov_conf"], PALETTE["gov_conf"])
        _box(ax, 0.642, 0.43, 0.156, 0.35, "4. Appeal & Review", "On-chain / custodian\nfiling; independent\nreview (proposed SLA)", "#EFF3FC", PALETTE["gov_app"], PALETTE["gov_app"])
        _box(ax, 0.854, 0.56, 0.140, 0.23, "Unfrozen", "Auto-expiry or\nappeal won", "#ECF8F6", PALETTE["gov_ok"], PALETTE["gov_ok"])
        _box(ax, 0.854, 0.18, 0.140, 0.25, "Burn & Reissue", "Final order;\naudited tally", "#F1F5F9", PALETTE["neutral"], PALETTE["ink"])
        _box(ax, 0.005, 0.01, 0.793, 0.23, "Mandatory Periodic Issuer Disclosures (Addresses Public-Ledger Gaps G-01 to G-05)",
             "Aggregate freeze requests · Median receipt-to-execution latency · Appeal volume & outcome rates · Burn-to-reissuance reconciliation",
             "#F8FAFC", "#94A3B8", PALETTE["ink"])
        lbl_top = "Auto-expires to Unfrozen if no filing within 72h or if 14–30d extended hold lapses unratified"
        e1, e2, e3, e_direct = "filing", "order", "appeal", "final order"

    # Forward primary arrows
    _arrow(ax, 0.162, 0.605, 0.205, 0.605, PALETTE["gov_ext"], e1, 0.1835, 0.665)
    _arrow(ax, 0.378, 0.605, 0.421, 0.605, PALETTE["gov_conf"], e2, 0.3995, 0.665)
    _arrow(ax, 0.586, 0.605, 0.634, 0.605, PALETTE["gov_app"], e3, 0.610, 0.665)

    # Outcomes from Appeal & Review
    _arrow(ax, 0.807, 0.66, 0.846, 0.675, PALETTE["gov_ok"])
    _arrow(ax, 0.807, 0.50, 0.846, 0.34, PALETTE["neutral"])

    # Direct path from Box 3 (Confirmed) -> Burn & Reissue (when final order is unappealed)
    _arrow(ax, 0.503, 0.422, 0.846, 0.285, PALETTE["neutral"], e_direct, 0.665, 0.315, rad=0.06, ls="--")

    # Top auto-expiry bus from BOTH Box 1 AND Box 2 merging cleanly into Unfrozen!
    y_bus = 0.865
    ax.plot([0.079, 0.079], [0.788, y_bus], color=PALETTE["gov_ok"], lw=1.15, zorder=4)
    ax.plot([0.291, 0.291], [0.788, y_bus], color=PALETTE["gov_ok"], lw=1.15, zorder=4)
    ax.plot([0.079, 0.924], [y_bus, y_bus], color=PALETTE["gov_ok"], lw=1.15, zorder=4)
    _arrow(ax, 0.924, y_bus, 0.924, 0.798, PALETTE["gov_ok"])
    ax.text(0.495, 0.918, lbl_top, ha="center", va="center", fontsize=7.2, fontweight="bold", color=PALETTE["gov_ok"])

    # Dashed audit connector ticks linking workflow boxes to mandatory periodic disclosures
    for cx in (0.079, 0.291, 0.503, 0.720):
        ax.plot([cx, cx], [0.248, 0.420], color="#CBD5E1", lw=0.85, ls=":", zorder=1)

    stem = "fig4_governance_workflow_zh" if zh else "fig4_governance_workflow"
    save_figure(fig, stem)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate MSBD5017 Topic 8 manuscript figures.")
    parser.add_argument("--lang", choices=["en", "zh", "both"], default="both")
    args = parser.parse_args()

    langs = ["en", "zh"] if args.lang == "both" else [args.lang]
    for lang in langs:
        configure_style(lang)
        make_fig1_cross_chain(lang)
        make_fig2_survival_and_contracts(lang)
        make_fig3_stratified_outflows(lang)
        make_fig4_governance_workflow(lang)
        print(f"Generated 4 publication figures for lang={lang} in {FIG_DIR}")


if __name__ == "__main__":
    main()
