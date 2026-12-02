# Observable Stablecoin Blacklist Events on Ethereum and TRON: Measurement, Survival, and Governance

> **Draft (2026-12-02).** This Markdown/HTML edition has **not** been synchronized with the v3 extension layer; the IEEE LaTeX drafts (`final-report-ieee.tex`, `final-report-ieee-cn.tex`) contain the v3 section. Do not submit this edition.

MSBD5017 Topic 8 · PENG Beining (21327035), CHANG Juxiao (21321562), LI Mingzheng (21263916) · HKUST

## Abstract

Public blockchains record stablecoin blacklist execution, yet empirical claims regarding enforcement intensity, freeze persistence, pre-freeze outflows, and regulatory accountability diverge because of misaligned windows, conflated balance definitions, and undated labels. Following strict *ex post*, aggregate-only compliance ground rules, we build an audit-verified measurement framework across Ethereum (USDT, USDC) and TRON (USDT), pairing an aligned 33-month cross-chain dataset (13,647 event logs) with an extended 6.4-year baseline. Over the aligned window, TRON recorded 4.26 times as many unnormalized USDT blacklist additions as Ethereum (8,064 versus 1,891), whereas Ethereum recorded higher contract-reported destruction ($653.52M versus $562.82M). Accounting for heavy right-censoring, Kaplan-Meier estimation shows neither Ethereum issuer reaches median unfreezing over six years, with 5-year remaining-frozen rates of 86.0% (USDT) versus 51.2% (USDC) and 5-year restricted mean survival times (RMST) of 1,629.7 versus 1,263.8 days. Across pre-freeze gross outflows, 0 of 189 OFAC-matched starts moved tokens within 24 hours—including 0 of 28 funded wallets (`D1` > 0; 95% CI 0.0-12.1%)—versus 9 of 13 starts ($5.90B) in an *ex post* 2026-10-29 cluster whose public trigger remains unknown. Full-universe bytecode scanning across 3,779 unique blacklisted Ethereum addresses shows smart contracts represent 17.78% of targets yet hold only 0.61% of cutoff balances (a 29.3x combined drop). We document five observability boundaries and translate them into a conceptual three-tier freeze and appeals design aligned with HKMA AML/CFT Guideline §§5.10-5.11 and EU MiCA.

---

## 1. Introduction

Fiat-referenced stablecoin issuers exercise programmable administrative control over circulating tokens through smart-contract blacklists [6, 7]. Industry disclosures report billions of dollars frozen across Ethereum and TRON, including multi-hundred-million-dollar actions coordinated with sanctions authorities, while freeze authority faces growing judicial and regulatory scrutiny. Although blacklist events themselves are recorded on public ledgers, empirical measurements of enforcement scale, freeze duration, pre-freeze capital movement, and compliance accountability frequently contradict one another because prior analyses mix incompatible windows, conflate freeze-time and cutoff-time balances, treat token destruction as unfreezing, or rely on undated third-party address labels.

**Related Work.** Prior blockchain compliance literature has examined consensus-layer OFAC censorship on Ethereum (Wahrstatter et al., WWW '24 [1]) and the economic impact of sanctions on privacy protocols such as Tornado Cash (Brownworth et al., NY Fed '24 [2]; Cristodaro et al., 2025 [3]). Recent work investigates issuer-level stablecoin blacklisting and transaction-ordering races (sanction-evasion MEV; Wu et al., 2026 [4]), while public dashboards such as TronScan [11] and `usdt.lawyer` [12] track blacklist events descriptively. On the policy side, regulators such as the Hong Kong Monetary Authority (HKMA [13]) and the European Union (MiCA [14]) mandate preventive controls and redemption integrity, and permissioned reference ledgers such as `hkchain` (the course's reference permissioned-ledger specification in which sanctions updates propagate via governance messages and blacklisting operates across governance, KYC officer, and flag closure paths) illustrate multi-path blacklisting. However, existing empirical studies rarely enforce an identical cross-chain UTC boundary, rarely reconcile freeze-time versus cutoff-time archival balances by exact address cohort, and do not apply Kaplan-Meier survival analysis [5] to heavily right-censored freeze durations.

**Research Questions and Organization.** Guided by the principle that public-ledger datasets are reproducible yet inherently incomplete, this report addresses four questions mapped monotonically across Sections 2-4:
1. **Methodological reliability (Section 2)**: What schema invariants, dual-RPC verification checks, and compliance ground rules are required to reconstruct stablecoin freeze lifecycles reliably?
2. **Cross-chain enforcement and issuer persistence (Sections 3.1-3.2)**: How do unnormalized USDT blacklist actions compare across Ethereum and TRON, and what do archival state reads, same-cohort accounting, and Kaplan-Meier analysis reveal about USDT versus USDC persistence?
3. **Contract targeting, public-record timing, and stratified outflows (Sections 3.3-3.4)**: What do full-universe bytecode scans, dated public records (OFAC SDN XML [8] and Binance's Proof-of-Reserves list [9]), and native ERC-20 transfers establish without look-ahead bias?
4. **Observability boundaries, bypass vectors, and compliant governance (Section 4)**: Which questions remain unanswerable from public ledgers alone, how do issuer blacklists compare against chain-level gates with holder identification, and how should conceptual freeze authority and appeals align with HKMA §§5.10-5.11 and EU MiCA?

---

## 2. Measurement Framework, Invariants, and Validation

### 2.1 Study Windows, Layer Separation, and Compliance Ground Rules

Reproducible empirical inference requires frozen observation boundaries, whereas prospective archival preservation requires post-cutoff ingestion. We separate an **Immutable Batch Layer** (generating 100% of the empirical tables, figures, and statistics in Section 3) from an optional **Post-Cutoff Archival Polling Layer** (`--live` mode) and a **Verification Layer**.

| Layer | Observation Window (UTC) | Scope & Volume | Role in Study |
|---|---|---|---|
| **Aligned cross-chain dataset** (Batch) | 2024-01-01 to 2026-10-01 excl. (33 complete months) | Eth USDT/USDC + TRON USDT: **13,647** events; **11,786** cutoff-address rows | Cross-chain trends, cumulative burns, and Ethereum Sep 2026 cutoff balances; byte-identical offline replay. |
| **Extended historical baseline** (Batch) | 2020-06-16 to 2026-11-13 excl. (Eth blocks 10,274,701-26,404,630) | Eth USDT/USDC (**5,970** logs) + TRON USDT (**10,251** logs) | Ethereum issuer lifecycles (`D1`/`D2`), Kaplan-Meier survival, contract targets, OFAC timing, outflows, and Binance case. |
| **Post-cutoff archival polling** (Optional) | From 2026-11-13 onward (`--live` mode, finalized logs only) | Dual-chain workers + rolling compaction (124 live logs merged) | *Ex post* event archival and prospective TRON `balanceOf` capture after freeze execution; strictly isolated from batch statistics. |

**Compliance and Ethical Ground Rules.** All empirical analysis in this study is strictly *ex post* and aggregate. We never analyze mempool signals, provide no operational guidance for moving funds ahead of a freeze, and do not classify pre-freeze outflows as evasion or infer causal enforcement effectiveness. The optional post-cutoff polling module ingests only already-finalized on-chain logs *after* freeze execution to address public TRON's lack of historical state queries; it neither predicts nor signals pending enforcement actions. Entity matching relies exclusively on dated official disclosures under strict `disclosure_date < event_date` ordering, avoiding speculative attribution or deanonymization.

### 2.2 Contract Event Taxonomy and Three Measurement Invariants

Ethereum logs cover Tether's `TetherToken` (`AddedBlackList`, `RemovedBlackList`, `DestroyedBlackFunds`) and Circle's `FiatToken` proxy (`Blacklisted`, `UnBlacklisted`) [6, 7]. TRON logs cover TRC-20 USDT; TRON USDC is excluded because Circle discontinued TRON support in February 2024 [7]. Each event is uniquely keyed per chain by `(contract, tx_hash, log_index)`. Three schema invariants separate data artifacts from issuer behavior:
- **Addition log vs. episode start**: Duplicate `freezing` logs for already-blacklisted addresses (`R9` non-transitions: 7 USDT, 54 USDC) remain in raw event counts but do not open new freeze episodes or `D1` balance rows.
- **Destruction vs. unfreezing**: Tether's `DestroyedBlackFunds` burns token balance without clearing the blacklist flag. Treating burns as terminal removals omitted 1,180 still-blacklisted USDT addresses in an early prototype.
- **Non-additive balances (`D1` vs. `D2`)**: `D1` records pre-event archival balances at genuine blacklist starts; `D2` records archival balances at the fixed cutoff block for all addresses still blacklisted (including 34 pre-window Ethereum USDT freezes: 29 pre-window-only plus 5 with in-window activity). Because populations and timestamps differ, `D1` and `D2` must never be summed.

### 2.3 Verification Coverage, Chain Asymmetry, and Live-Archive Caveats

We distinguish **offline byte-identical replay** of bundled derived tables (all aligned tables plus 33 SHA-256-verified archival tables) from full raw-input replication, which requires the unbundled raw archive (`data/raw/`). Verification strength is asymmetric across chains: Ethereum uses two independent archive RPC providers with exact block-hash checks, whereas TRON relies on TronGrid for both event indexing and receipt verification (establishing index-receipt consistency rather than independent node consensus).

| Verification Check | Result | Scope & Independence |
|---|---|---|
| Aligned offline replay | **13,647 / 13,647** logs; **11,786** cutoff rows | Byte-identical clean-directory rebuild (`verify_delivery.py`) |
| Ethereum Sep 2026 state | **2,788 / 2,788** verified | Dual archive RPC agreement (`getBlackListStatus`, `balanceOf`) |
| Ethereum baseline audit | **5,970** logs; **9,482** balances; **26/26** signoff | Independent archive RPCs + manual stratified Etherscan review |
| Archival table checksums | **33 / 33** manifest files SHA-256 verified | Offline replay integrity of derived archival tables (`data/raw/` unbundled) |
| TRON receipt checks | **12/12** add/remove; **5/5** burn receipts | Single provider (TronGrid): index-receipt agreement, not independent consensus |
| Binance dual-freeze check | **4 / 4** provider-transaction checks | Two independent Ethereum RPCs (Tenderly & MEV Blocker) |
| Rolling archive & tests | **16,345** compacted; **12 / 12** unit tests pass | SHA-256 compaction, zero overrides, pagination, checkpoints, label dates |

In the bundled rolling archive (`merge_live_archive.py --write`), 16,221 historical logs and 124 post-cutoff logs (39 Ethereum, 85 TRON) compact into 16,345 deduplicated events with zero historical overrides, 113-address watchlist screening, and SHA-256 verification. When a live worker admits a finalized `freezing` event, it queries `balanceOf(address)` immediately to build a prospective TRON balance archive. Two methodological caveats apply: (1) because frozen addresses cannot transfer tokens *out* but can still receive transfers *in*, a capture delay `L` implies `B(t + L) >= B(t)` (upward bias) unless an observable `DestroyedBlackFunds` event intervenes; and (2) because the 124 bundled backfill events predated live balance capture (`live_balances_captured = 0`), steady-state arrival latency percentiles (`L_p50`, `L_p95`, `L_p99`) and sustained production TRON capture rates remain unbenchmarked. As an auxiliary proof-of-concept for TRON balance checks without archive nodes, a synchronized latest-state read on 16 recent freezes (8 per chain at 2026-11-21 09:13:59 UTC) confirmed 16/16 positive balances ($2.22M Ethereum vs. $2.88M TRON), though recency selection precludes population inference.

---

## 3. Empirical Results

### 3.1 Aligned Cross-Chain Enforcement and Exact Balance Reconciliation

Over the aligned 33-month UTC window, TRON recorded **4.26 times** as many unnormalized USDT blacklist additions as Ethereum (8,064 versus 1,891), peaking at 1,069 in July 2025. Because these counts are *not normalized* by circulating USDT supply, active holder counts, or transfer volume, they quantify raw contract enforcement frequency rather than relative illicit-activity rates. Conversely, Ethereum recorded higher cumulative contract-reported destruction ($653.52M versus $562.82M USDT) from fewer burn events (619 versus 920), driven in part by a $233.1M single-month Ethereum burn in June 2025.

![Figure 1: Cross-chain blacklist dynamics over the aligned 33-month UTC window (Jan 2024 - Sep 2026).](figures/fig1_cross_chain_dynamics.png)

| Metric | Eth USDT | TRON USDT | Eth USDC |
|---|---:|---:|---:|
| Blacklist additions (`freezing`) | 1,891 | 8,064 | 689 |
| Removal logs (`unfreezing`) | 294 | 949 | 221 |
| Destruction logs (`destruction`) | 619 | 920 | 0 (structural) |
| Destroyed amount (USD millions) | $653.52M | $562.82M | N/A |
| Cutoff rows: blacklisted / removed | 2,788 / 343 | 7,697 / 958 | — |
| Archive-verified cutoff balances | 2,788 / 2,788 | 0 / 7,697 | — |
| Verified Sep 2026 balance (USDT) | $857.92M | Unavailable | — |

The 11,786 cutoff-address rows reconcile cleanly into 10,485 addresses still blacklisted at 2026-09-30 (2,788 Ethereum + 7,697 TRON) plus 1,301 addresses removed before cutoff (343 Ethereum + 958 TRON). Because public TRON `eth_call` exposes latest state only [10], historical TRON cutoff balances are marked unavailable. Cross-checking two external TRON balance indices [11, 12] against the 8,064 TRON addition logs matched 7,129 rows on TronScan (935 unmatched) and 7,477 on the secondary index (587 unmatched); among 6,555 overlapping records, 5,481 agreed exactly and 1,074 (16.4%) differed—reflecting external *balance-value* disagreement rather than disagreement over the existence of the 8,064 contract logs.

Across the extended 6.4-year baseline (Jun 2020 - Nov 2026), TRON recorded 9,247 USDT addition logs (1,004 removals; 9,208 distinct in-window addresses) versus 3,181 on Ethereum (345 removals; 3,171 distinct in-window addresses, which plus 34 pre-window freezes yields the 3,205 cumulative unique Ethereum USDT addresses), an unnormalized log ratio of 2.91 times. The table below reconciles the two Ethereum USDT cutoff balances across September 30 and November 13, 2026 to exact unrounded zero residual (**92.5% = +$1,381.82M** from 9 newly frozen USDT addresses in the 2026-10-29 cluster):

| Reconciliation Component | Addresses | USDT Balance |
|---|---:|---:|
| Aligned cutoff active (2026-09-30) | 2,788 | $857,919,839.51 |
| Removed between Oct 1 and Nov 13 | 0 | $0.00 |
| Net change on 2,788 persisting (burns/inflows) | — | -$3,497,308.42 |
| Added in 2026-10-29 cluster (USDT) | +9 | +$1,381,816,603.23 |
| Added in other Oct 1-Nov 13 freezes | +70 | +$116,303,453.35 |
| **Extended `D2` active (2026-11-13)** | **2,867** | **$2,352,542,587.68** |

*Note: 2,867 comprises 2,838 in-window rows (2,833 open core episodes + 5 pre-window freezes with in-window activity) plus 29 pre-window-only freezes; adding 338 unfrozen addresses yields 3,205 unique ever-frozen Ethereum USDT addresses (= 3,171 in-window + 34 pre-window). Exact unrounded residual: $0.00 ($0.01 displayed sum difference from 2-decimal rounding of 6-decimal USDT units).*

### 3.2 Ethereum Issuer Lifecycles, Survival, and Same-Cohort Balances

Under five enforced preconditions (identical window, taxonomy, missingness rule, `archive_eth_call` source, and match layer), Ethereum USDT and USDC compare as follows across the extended baseline:

| Metric | Ethereum USDT | Ethereum USDC | Difference (USDT - USDC) |
|---|---:|---:|---:|
| Core logs: total (`freezing` / `unfreezing` / `destruction`) | 4,786 (3,181 / 345 / 1,260) | 1,184 (957 / 227 / 0) | +3,602 (+2,224 / +118 / N/A) |
| Genuine freeze episode starts (`R9` duplicates excluded) | 3,174 (7 `R9`) | 903 (54 `R9`) | +2,271 |
| Closed / right-censored episodes at cutoff (censored %) | 341 / 2,833 (89.3%) | 197 / 706 (78.2%) | +144 / +2,127 (+11.1 pp) |
| Closed-only duration: median / P90 (days) | 385.85 / 575.82 | 305.72 / 956.38 | +80.12 / -380.56 |
| Kaplan-Meier `S(1y)` / `S(3y)` / `S(5y)` remaining frozen | 94.5% / 87.1% / 86.0% | 86.8% / 51.2% / 51.2% | +7.7 / +35.9 / +34.8 pp |
| Restricted mean survival time: 3-year / 5-year RMST (days) | 998.58 / 1,629.73 | 889.95 / 1,263.77 | +108.63 / +365.96 days |
| `D1` balance at freeze: total / median | $3,325.82M / $35,380.00 | $988.77M / $0.00 | +$2,337.05M / +$35,380.00 |
| `D2` balance at cutoff: total / mean / median | $2,352.54M / $820.6K / $0.01 | $961.69M / $1,362.2K / $0.00 | +$1,390.85M / -$541.6K |
| `D2` tail concentration: P90 / P99 / Top-10 share | $452.7K / $7.63M / 66.3% | $167.5K / $3.00M / 94.3% | -28.0 pp Top-10 share |
| Same-cohort persisting `D1` -> `D2` (burns / implied non-burn) | -18.25% (-$788.26M / +$263.27M) | 0.00% ($0.00 / $0.00) | -18.25 pp net change |
| OFAC event-level match rate (all core logs) | 2.05% (98 / 4,786) | 8.02% (95 / 1,184) | -5.98 pp (3.23% combined) |

*Notes: Nominal log-rank chi-square = 173.7 (p < 10^-38) is secondary to S(t) curves and RMST due to batch-unfreezing clustering. Exact same-address persisting cohorts cover 2,833 USDT and 706 USDC addresses ($0.00 residual after accounting for unfrozen exits of -$449.67M USDT and -$27.07M USDC). Event-level OFAC matches count all log classes (98 USDT, 95 USDC); Section 3.4 analyzes the 95 USDT and 94 USDC dated freeze starts.*

![Figure 2: Ethereum 6.4-year baseline persistence and smart-contract targeting asymmetry.](figures/fig2_survival_and_contracts.png)

- **Kaplan-Meier survival, batch sensitivity, and P90 reversal**: Because 89.3% of USDT and 78.2% of USDC episodes remain open at cutoff, closed-episode medians severely understate persistence. Under Kaplan-Meier estimation [5], *neither issuer reaches median unfreezing* over six years: USDT declines gradually to `S(5y) = 86.0%` (95% CI 84.5-87.5%; 5-year RMST 1,629.7 days), whereas USDC stays near `S(2y) = 86.2%` before dropping sharply to `S(3y) = 51.2%` (95% CI 45.4-57.0%; 5-year RMST 1,263.8 days). That concentrated batch-unfreezing wave near 2.5-3 years explains why USDC's closed P90 (956.4 days) exceeds USDT's (575.8 days). Because batch unfreezing and repeat-address episodes violate strict independence, we treat survival curves and RMST effect sizes as primary findings and the nominal log-rank statistic (chi-square = 173.7, p < 10^-38) as secondary descriptive context.
- **Extreme right-skewed balance concentration**: Top-10 addresses hold **66.3%** ($1.56B) of Ethereum USDT `D2` value and **94.3%** ($906.7M) of USDC `D2` value, while 51.4% of USDT cutoff addresses hold <$1 (48.7% exact zero) and 73.9% of USDC cutoff addresses hold exact zero.
- **Same-cohort `D1` -> `D2` accounting decomposition**: Because aggregate `D1` and `D2` span different address sets, raw totals (USDT -29.26%, USDC -2.74%) cannot be attributed directly to burns. Decomposing by exact address identity ($0.00 residual) reveals that nearly half of USDT's raw -$973.27M gap came from 338 unfrozen addresses exiting (-$449.67M), alongside -$6.1K prior re-freeze episodes and +$1.39M from 34 pre-window freezes (29 pre-window-only + 5 with in-window activity). Across the **same 2,833 persisting USDT addresses** ($2,876.14M -> $2,351.16M; net -$524.99M or -18.25%), post-freeze `DestroyedBlackFunds` burns removed **-$788.26M (-27.41%)**, partially offset by an **implied net non-burn balance increase of +$263.27M (+9.15%)** (computed as net balance change plus contract-reported burns). Conversely, 100% of USDC's raw -$27.07M decline came from 197 unfrozen addresses exiting; across the **same 706 persisting USDC addresses** ($961.69M -> $961.69M), net change is **exactly $0.00**, reflecting Circle's absence of a burn function and its two-way transfer block.
- **OFAC coverage and sensitivity**: Circle's event-level OFAC match rate (8.02%) is nearly four times Tether's (2.05%; 3.23% combined). Switching timestamp precision from seconds to days shifts the closed-median difference marginally (80.12 to 81.00 days), and retaining unlabelled rows alters zero core counts.

### 3.3 Smart-Contract Targeting and Collateral Constraints

Remaining on the same 6.4-year Ethereum full-universe baseline, querying `eth_getCode` at block 26,404,630 across all **3,779 unique blacklisted Ethereum addresses** classifies 672 targets (17.78%) as smart contracts. While no verified network-wide base rate of contracts among active stablecoin holders is available locally, we internally identify a sharp **29.3x combined drop** between contract target share (17.78%) and combined `D2` frozen value share (0.61%, $20.10M of $3,314.24M): USDT drops 33.1x (20.50% -> 0.62%) and USDC drops 19.6x (11.30% -> 0.58%).

| Token | Total Addresses | EOA | Smart Contracts (%) | Contract `D1` Share | Contract `D2` Share |
|---|---:|---:|---:|---:|---:|
| USDT | 3,205 | 2,548 | 657 (20.50%) | 2.34% ($77.95M) | 0.62% ($14.57M) |
| USDC | 903 | 801 | 102 (11.30%) | 1.92% ($18.99M) | 0.58% ($5.53M) |
| **Combined (deduplicated)** | **3,779** | **3,107** | **672 (17.78%)** | **2.25% ($96.94M)** | **0.61% ($20.10M)** |

*Deduplicated across tokens: 329 addresses were blacklisted on both USDT and USDC (`3,205 + 903 - 329 = 3,779`).*

### 3.4 OFAC Timing, Stratified Pre-Freeze Outflows, and Binance Case

Zooming from the full Ethereum baseline to dated public-record subsets, matching the 5,970 core logs against OFAC SDN Advanced XML records [8] yielded 193 address-matched events (3.23% combined), covering 95 USDT and 94 USDC freeze starts with entity-level day-precision designation dates. Within the 0-365 day subset, 66.1% of USDT and 65.7% of USDC freezes coincided with the same UTC calendar day as designation (median 0 days). Because entity-level day timestamps cannot establish intra-day ordering between public announcement and freeze execution, do not record private request arrival times, and cover only 3.23% of logs, same-day coincidence neither proves response speed to public notices nor generalizes to the unmatched 96.77%.

| Token | Dated Starts | `< 0d` | `> 365d` | `0-365d` | Median | P90 | Same-Day Share |
|---|---:|---:|---:|---:|---:|---:|---:|
| USDT | 95 | 3 | 36 | 56 | 0 d | 108 d | 66.1% (37/56) |
| USDC | 94 | 0 | 27 | 67 | 0 d | 1 d | 65.7% (44/67) |

**Pre-Freeze Gross Outflows Across Stratified Cohorts.** To prevent already-empty wallets from inflating zero-outflow denominators, we stratify by freeze-time balance (`D1` > 0 vs. `D1` = 0) across three explicit Ethereum cohorts and report descriptive Wilson 95% confidence intervals (without post-selection hypothesis-test *p*-values on the *ex post* 2026-10-29 cluster):

| Cohort (n) | 24h Non-Zero Rate (Wilson 95% CI) | 24h Gross Outflow | 7d Gross Outflow | Freeze Balance (`D1`) |
|---|---:|---:|---:|---:|
| **2026-10-29 Multi-Address Cluster** (13) | **9/13 · 69.2% [42.4%, 87.3%]** | **$5,902.40M** | **$8,427.46M** | **$2,005.07M** |
| **Top 12 Non-OFAC High-Value** (12; all `D1` > 0) | 0/12 · 0.0% [0.0%, 24.2%] | $0.00 | $125.96M (2/12) | $587.43M |
| **OFAC `D1` > 0 Subset** (28; 20 USDT + 8 USDC) | 0/28 · 0.0% [0.0%, 12.1%] | $0.00 | $104 (1/28) | $0.46M |
| **OFAC Non-Same-Day Subset** (108; gap ≠ 0d) | 0/108 · 0.0% [0.0%, 3.4%] | $0.00 | $104 (1/108) | $0.45M |
| **OFAC All Matched** (189; 161 had `D1` = $0) | 0/189 · 0.0% [0.0%, 2.0%] | $0.00 | $104 (1/189) | $0.46M |

*Notes: The 2026-10-29 cluster comprises 9 USDT + 4 USDC starts (including 2 dual-token starts on `0x28c6...1d60`); stratified by `D1`, 4/8 (50.0%, CI 21.5-78.5%) among `D1` > 0 and 5/5 (100.0%, CI 56.6-100.0%) among `D1` = $0 had outgoing transfers in the prior 24h while holding $0 at freeze time; public causal trigger is unknown. The OFAC non-same-day subset includes 17 addresses with `D1` > 0 (0/17 non-zero in 24h, CI 0.0-18.4%). In the 30-day window, 5 OFAC USDT starts moved $0.17M and 1 USDC start (Lazarus Group, `0x098b...2f96`) moved $25.50M (total $25.67M across 6 starts).*

![Figure 3: Pre-freeze gross ERC-20 outgoing transfer volume across stratified Ethereum cohorts.](figures/fig3_stratified_outflows.png)

**Dated Public-Record Case: Binance Reserve Wallet.** Matching Binance's dated Proof-of-Reserves list (2022-11-10: 11 Ethereum and 8 TRON addresses [9]) strictly under `disclosure_date < event_date` identified dual Ethereum freezes of `0x28c6...1d60` on 2026-10-29 and zero matches across the 8 TRON addresses: Tether froze the wallet at 22:06:23 UTC (block 26,301,278, `D1` = $1.35M USDT), and Circle froze the same wallet **107 minutes later** at 23:53:35 UTC (block 26,301,812, `D1` = $0.05M USDC), verified 4/4 across Tenderly and MEV Blocker. Contract logs cannot identify the triggering sub-account, legal order, or private request arrival time.

---

## 4. Observability Boundaries, Bypass Analysis, and Compliant Governance

### 4.1 Five Persistent On-Chain Observability Boundaries

Public ledgers measure freeze counts, survival curves, archival balances, and bytecode structure accurately, yet five governance-critical questions remain unanswerable from public on-chain data alone:
1. **Exchange-directed pre-freeze outflows (G-01)**: Formally closed as `not_reportable` because exchanges do not publish deposit addresses and free static label lists lack validity dates, introducing look-ahead bias.
2. **Private request latency (G-02)**: Logs record on-chain execution, not when subpoenas or court orders reached issuers; OFAC XML lacks sub-day release timestamps.
3. **Unmatched freezes (G-03)**: 96.77% of Ethereum logs have no OFAC match; public ledgers cannot identify or apportion their triggering sources (e.g., sealed court orders, private law-enforcement requests, or internal risk controls).
4. **Historical TRON balances (G-04)**: Public TRON nodes expose latest state only, preventing retrospective cutoff reconstruction across 7,697 TRON addresses.
5. **Off-chain re-issuance and cross-chain hops (G-05)**: Logs do not link `DestroyedBlackFunds` burns to off-chain re-issuance or trace bridged/mixed funds.

### 4.2 Issuer Blacklists vs. Chain-Level Gates and Holder Identification

| Dimension | Issuer Contract Blacklist (USDT / USDC) | Chain-Level Gate (Permissionless) | Chain-Level Gate with Holder ID (KYC / DID, e.g., `hkchain`) |
|---|---|---|---|
| **Wrapped tokens & bridges** | **High bypass risk**: once tokens enter bridge escrow, freezing the user EOA cannot freeze bridged derivatives, while freezing the bridge harms innocent holders. | Moderate: consensus blocks target addresses locally, but bridged assets on destination chains remain outside chain control. | **Lowest within-chain bypass**: identity-bound entry/exit restricts movement across fresh wallets; leakage persists at external non-KYC bridges. |
| **DeFi liquidity pools (LP / lending)** | **Severe collateral constraint**: blacklisting a shared pool locks all honest LPs, consistent with the observed ~0.6% `D2` contract value share. | Comparable collateral risk whenever enforcement targets shared pool contracts rather than individual user transactions. | Can revoke a verified holder's signing privileges across pools without freezing the shared pool contract. |
| **Custodial exchange wallets** | **Pooled spillover** (evidenced by `0x28c6...1d60`): freezes the entire omnibus hot wallet rather than a single sub-account. | Comparable spillover when targeting exchange omnibus addresses. | Separates omnibus custodian operations from individual identified holders via role-based permissions. |

Introducing chain-level holder identification—exemplified by permissioned reference architectures such as `hkchain`, where sanctions updates propagate via governance messages and blacklisting operates across three accountable paths (governance, KYC officer, and flag closure)—substantially narrows within-chain bypass and isolates individual verified holders without freezing shared liquidity pools, although leakage still persists whenever assets exit through non-KYC cross-chain bridges.

![Figure 4: Conceptual three-tier freeze authority and bounded appeal state machine.](figures/fig4_governance_workflow.png)

### 4.3 Freeze Key Authority, Appeals, and Regulatory Alignment

In Hong Kong, the HKMA's *Guideline on Anti-Money Laundering and Counter-Financing of Terrorism (For Licensed Stablecoin Issuers)* [13] outlines preventive on-chain controls in Section 5 (§5.10(a) blockchain analytics, §5.10(b) blacklisting, and §5.10(c) prompt freezing upon regulatory, law-enforcement, or court requests), and stipulates in §5.11 that unless a licensee demonstrates the effectiveness of such risk-mitigating measures for unhosted wallets, heightened holder-identification obligations apply. In the European Union, MiCA [14] imposes parallel governance and redemption-integrity duties on authorized e-money token issuers. **Jurisdictional scope must remain strictly bounded:** Circle operates an EU-authorized USDC entity under MiCA, whereas Tether (USDT) is not MiCA-authorized; empirical findings from USDT therefore serve as structural design evidence for regulated issuers rather than direct MiCA compliance claims against Tether.

Evaluating freeze-key authority (issuer alone, chain governance, or court-triggered oracle) against our empirical findings motivates a **conceptual governance architecture** rather than a legally validated compliance mechanism:

- **Three-tier freeze authority (conceptual parameter design)**: Concentrating indefinite unilateral power in a single issuer key leaves 78-89% of freezes open without public justification, whereas expiring an unconfirmed emergency freeze after 72 hours would default to silently releasing contested funds because formal court orders typically take weeks. Our conceptual workflow separates three tiers with regulator-calibrated parameters: (1) `Provisional` (72-hour issuer emergency lock for active exploit containment); (2) `Extended Hold` (proposed 14-30 day bridge unlocked only by logging a court or law-enforcement docket commitment `filing_hash`, preventing premature release while binding orders remain pending); and (3) `Confirmed` (ratified by a court-authorized oracle or licensed compliance council). Automatic expiry to `Unfrozen` triggers only if no filing is logged within 72 hours or if the extended hold lapses unratified.
- **Bounded appeal state machine and omnibus end-user path**: Because unfreezing among closed episodes occurs after medians of 306-386 days (USDC P90 reaching 956 days), contracts should emit a reason taxonomy, a privacy-preserving legal-order hash, and a receipt timestamp across `Provisional -> Extended Hold -> Confirmed -> Appeal & Review -> Unfrozen` or `Burn & Reissue` (with a direct path from `Confirmed` to `Burn & Reissue` upon unappealed final orders). For pooled custodial hot wallets (`0x28c6...1d60`), affected end-users cannot sign directly on-chain and require an off-chain sub-account audit trail routed through the licensed custodian to initiate appeals.
- **Mandatory periodic issuer disclosures**: Because public ledgers alone cannot prove mitigation efficacy over unhosted wallets (implicating HKMA §5.11) or close gaps G-01 through G-05, regulators should pair on-chain auditability with standardized periodic issuer reports covering aggregate request counts, median receipt-to-execution latency, appeal volume and outcome rates, and burn-to-reissuance reconciliations.

---

## 5. Conclusion and Reproducibility

This study demonstrates that rigorous empirical measurement of stablecoin blacklisting requires explicit schema invariants, exact same-cohort balance accounting, and survival-analytic treatment of right-censoring rather than raw event aggregates or undated third-party labels. Across our cross-chain and Ethereum baselines, three overarching lessons emerge for researchers and regulators: (1) enforcement architecture diverges sharply by chain and issuer—combining unnormalized high-frequency TRON actions with high-value Ethereum burns, structurally distinct USDT versus USDC unfreezing hazard shapes, and contract-level transfer-block asymmetries verified to $0.00 accounting residual; (2) empirical claims about pre-freeze capital flight and smart-contract targeting require strict balance stratification (`D1` > 0) and collateral-damage framing rather than post-selection significance tests; and (3) because five persistent observability gaps prevent public ledgers from establishing private request latency, exchange-directed flight, or mitigation efficacy over unhosted wallets under HKMA §§5.10-5.11 and EU MiCA, transparent accountability requires pairing on-chain auditability with conceptual three-tier freeze controls, bounded formal appeals (including custodial sub-account routes), and standardized periodic issuer disclosures. Consistent with the compliance ground rules in Section 2.1, all analysis remains strictly *ex post*, aggregate, and bounded to verified jurisdictional scopes.

Reproduction separates three dependency tiers:
1. **Offline verification & core statistics (Python 3.10+ stdlib only)**: `scripts/verify_delivery.py` (byte-identical replay + 33/33 SHA-256 checks), `scripts/compute_revision_stats.py`, and 12 unit tests (`python3 -m unittest discover -s tests -v`).
2. **Offline figure regeneration (`matplotlib`, `numpy`)**: `scripts/generate_paper_figures.py --lang both`.
3. **Optional online RPC checks & raw re-fetching (public RPC endpoints)**: `scripts/verify_delivery.py --online` and `scripts/analyze_*.py`.

Team-authored derived tables, scripts, and figures are bundled solely for academic review and non-commercial research reuse (see `LICENSE`; third-party frontend dependencies retain their respective open-source licenses); raw unbundled archive snapshots (`data/raw/`) are documented separately in `DATASET.md`.

## References

1. A. Wahrstatter et al., "Blockchain censorship," in *Proc. ACM Web Conf. (WWW '24)*, 2024, arXiv:2305.18545.
2. A. Brownworth, J. Durfee, M. J. Lee, and A. Martin, "Regulating decentralized systems: Evidence from sanctions on Tornado Cash," Federal Reserve Bank of New York Staff Reports, No. 1112, 2024.
3. R. Cristodaro, B. Kraner, and C. J. Tessone, "The impact of sanctions on decentralised privacy tools: A case study of Tornado Cash," arXiv:2510.09443, 2025.
4. D. Wu, Y. Bai, S. Ren, X. Zhang, Y. Cao, X. Wang, W. Wen, and J. Liu, "Ordering power is sanctioning power: Sanction evasion-MEV and the limits of on-chain enforcement," arXiv:2603.27739, 2026.
5. E. L. Kaplan and P. Meier, "Nonparametric estimation from incomplete observations," *J. Amer. Stat. Assoc.*, vol. 53, no. 282, pp. 457-481, 1958, doi:10.1080/01621459.1958.10501452.
6. Tether Operations Limited, *TetherToken.sol* (Ethereum USDT) and Supported Protocols, https://tether.to/en/supported-protocols/ (accessed Nov. 18, 2026).
7. Circle Internet Financial, *FiatToken / Blacklistable.sol* and Discontinuing Support for USDC on TRON, Feb. 21, 2024.
8. U.S. Dept. of the Treasury (OFAC), "Specially Designated Nationals (SDN) Advanced XML," snapshot Nov. 18, 2026, https://sanctionslistservice.ofac.treas.gov/.
9. Binance, "Official Proof-of-Reserves Wallet Disclosure," Nov. 10, 2022, https://www.binance.com/en-AU/blog/community/2895840147147652626.
10. TRON Network, "TronGrid Events API and TRON `eth_call` Specification," https://developers.tron.network/reference/eth_call (accessed Nov. 18, 2026).
11. TronScan, "TronScan Blacklist Deep-Analysis API," https://docs.tronscan.org/en/api/deep-analysis/blacklist (accessed Nov. 18, 2026).
12. `usdt.lawyer`, "Public Stablecoin Blacklist Event Archive and Secondary Balance Index," https://usdt.lawyer/ (accessed Nov. 18, 2026).
13. Hong Kong Monetary Authority (HKMA), "Guideline on Anti-Money Laundering and Counter-Financing of Terrorism (For Licensed Stablecoin Issuers)," Section 5: Ongoing Monitoring for Stablecoins in Circulation, §§5.10-5.11, https://www.hkma.gov.hk/.
14. European Parliament and Council, "Regulation (EU) 2023/1114 on Markets in Crypto-Assets (MiCA)," *Official Journal of the EU*, 2023.
