# BlackList — Observable Stablecoin Blacklist Events (Ethereum, TRON, Base & Arbitrum)

MSBD5017 Topic 8 · PENG Beining, CHANG Juxiao, LI Mingzheng

**Repository**: <https://github.com/beihailee/BlackList> · **Tag**: `v3.2.1` · **License**: course review & non-commercial academic reuse ([LICENSE](LICENSE))

---

## Grading Quick Start: compile · deploy · test

This is a Python project plus a prebuilt local dashboard. **Verification, the test suite, and the dashboard
need no API key, no RPC endpoint and no network access** — only Python and the data snapshot from the
GitHub Release.

### 0. Prerequisites

| Requirement | Version | Needed for |
| --- | --- | --- |
| Python | 3.10+ (tested 3.12 / 3.13) | everything (verification, tests, dashboard) |
| Data snapshot | `BlackList_v3_data.zip` (~58 MB, GitHub Release) | all checks — `data/` is **not** in git (too large) |
| Node.js | 20+ (optional) | only if you want to rebuild `dashboard/` (prebuilt `dist/` is committed) |
| pandas / matplotlib (optional) | see `requirements.txt` | only optional re-analysis & figure redrawing |

### 1. Clone the repository

```bash
git clone https://github.com/beihailee/BlackList.git
cd BlackList
```

### 2. Add the data snapshot (one-time, ~58 MB)

Download the Release asset and unpack it **into the repository root**:

```bash
curl -L -O https://github.com/beihailee/BlackList/releases/download/v3.2.1/BlackList_v3_data.zip
unzip BlackList_v3_data.zip -d .
# expected result: data/{recon,observations,derived,samples,raw/...} appear next to README.md
```

Integrity: `sha256 8ff2dafb5626b9ce886f5698a7c6c7e7868410005bc62b86cf4738182d26fc6b` (also in [`CHECKSUMS.sha256`](CHECKSUMS.sha256)).

> Where the data comes from: GitHub → **Releases** → tag `v3.2.1` → asset `BlackList_v3_data.zip`. `data/` is intentionally not in git — one internal file is 128 MB, above GitHub's 100 MB per-file limit.

### 3. Compile / build

* **Python code**: no build step. Everything used by the graded checks is Python standard library.
* **Dashboard frontend**: already built (`dashboard/dist/` is committed) — no `npm` needed.
  Optional rebuild only: `cd dashboard && npm ci && npm run build && cd ..`
* Optional full analysis stack: `python3 -m pip install -r requirements.txt`

### 4. Run the tests (expected output)

Run from the repository root:

```bash
python3 scripts/verify_delivery.py
# expected: 7 lines starting with "PASS", exit code 0
#   PASS  Historical release: Ethereum 5,970, TRON 10,251, ...
#   PASS  Aligned release: 13,647 events, 33 months, 11,786 cutoff-address rows, ...
#   PASS  Dashboard assets, downloadable tables and local report links
#   ... (7 in total)

python3 -m unittest discover -s tests -v
# expected: "Ran 81 tests in ~2s" followed by "OK" (0 skipped when data/ is present)
```

Optional stronger checks (still offline unless noted):

```bash
python3 scripts/audit_dataset.py --check        # 67/67 contract audits
python3 scripts/compute_revision_stats.py       # recompute paper statistics
python3 scripts/verify_analysis.py              # recompute extension analyses from fixed snapshots
python3 scripts/verify_delivery.py --online     # optional: live RPC spot-check (needs network)
```

### 5. Deploy / run the system

The system is a local server (no cloud deployment required):

```bash
python3 scripts/dashboard.py --port 8778
# open http://127.0.0.1:8778  (8 pages; offline snapshot mode)
```

* macOS shortcut: double-click `启动审核看板.command`.
* Live mode (optional; needs RPC endpoints in `.env`, see `.env.example`):
  `python3 scripts/dashboard.py --live --port 8778`
* Other ports: `--port 8779` if 8778 is busy.

### 6. Optional: live collection — which APIs to register

Offline reproduction needs **no** keys. Only re-collection / live monitoring needs accounts; copy
[`.env.example`](.env.example) to `.env` and fill the variables you use (`.env` is git-ignored).

| Service | Env variable | Used for | Register at | Free tier / notes |
| --- | --- | --- | --- | --- |
| Ethereum archive RPC (Alchemy / QuickNode / Ankr / Tenderly) | `ETHEREUM_ARCHIVE_RPC_URL` | historical `balanceOf` / `eth_getCode`, rebuilding the Ethereum baseline | provider site | required only for re-collection |
| Etherscan V2 | `ETHERSCAN_API_KEY` | log/receipt reference; Arbitrum second source | <https://etherscan.io/apis> | free 3 req/s, 100k/day; **Base needs a paid plan** |
| TronGrid | `TRONGRID_API_KEY` | TRON event backfill and live monitor | <https://www.trongrid.io/> | 429-prone; scripts pace and retry |
| TronScan | `TRONSCAN_API_KEY` | tracker blocklist snapshot | <https://tronscan.org/> | 100 rows/page |
| CourtListener | `COURTLISTENER_API_TOKEN` | federal court docket enumeration | <https://www.courtlistener.com/> | free 5 req/min, 125/day |
| Dune | `DUNE_API_KEY` | CEX labels, L2 events, pre-freeze outflows, graph inputs | <https://dune.com/> | project's trial ended; all results are bundled offline as CSV |
| OpenSanctions | *(no key)* | multi-list sanctions snapshot | <https://www.opensanctions.org/> | bulk download |
| Tenderly / drpc / publicnode | `ETH_MONITOR_RPC`, `ETH_MONITOR_REFERENCE_RPC` | dual-source finalized live check | public endpoints | block-range limits; must be different hosts |

Live mode: `python3 scripts/dashboard.py --live --port 8778` (pulls ETH/TRON events every 120 s and keeps
them **isolated** from the fixed study dataset). Full details: [`docs/data-sources-and-pipeline.md`](docs/data-sources-and-pipeline.md).

### 7. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `verify_delivery.py` reports missing files / data digest mismatch | data snapshot not unpacked at the repository root — repeat step 2 and check `data/recon/` exists |
| `unittest` finds 0 tests | run from the repository root; use `python3 -m unittest discover -s tests` |
| Dashboard shows "degraded / warning" blocks | some `data/` blocks are missing; re-unpack the data snapshot |
| `ModuleNotFoundError: pandas` | only optional analyses need it: `python3 -m pip install -r requirements.txt` |
| `Address already in use` | choose another port: `--port 8779` |
| No API key configured | expected — graded checks are fully offline; keys are only for re-collection |

### 8. Repository map

```
scripts/      collection, reconstruction, verification and the dashboard server
tests/        81 offline unit tests (stdlib only)
docs/         40+ methodology / data-dictionary / boundary documents, Dune SQL, ADRs
dashboard/    React + Vite source and prebuilt dist/ (8 views)
config/       study scope, contract fingerprints, lifecycle cases, label registry
data/         provided by the Release snapshot (not committed)
README.md     this file   ·  SUBMISSION.md  submission notes & key results
```

Research context, key numbers and limitations: [`SUBMISSION.md`](SUBMISSION.md) §4/§7.
Data dictionary and reproduction boundary: [`DATASET.md`](DATASET.md), [`docs/reproducibility.md`](docs/reproducibility.md).

---
MSBD5017 Topic 8 研究 Ethereum 和 TRON 上可观测的稳定币黑名单事件。课程交付版包括同窗固定研究数据集、历史基线快照、持续实时采集看板和 Binance 公开钱包案例。

## 同窗研究数据集与看板

双击 `启动审核看板.command` 可在 <http://127.0.0.1:8778> 启动实时同步模式查看新版（默认带 `--live`）。趋势图和金额区都使用 2024-01-01 至 2026-10-01（UTC，不含结束点）的 33 个完整月份。逐笔事件、月度汇总、期末地址与来源清单可从看板下载。离线快照浏览可运行 `python3 scripts/dashboard.py --port 8778`。 [数据字典和复现命令](docs/aligned-study.md)

看板另有 **「链上扩展」** 页：Base / Arbitrum USDC 黑名单事件与 2026-10-01 截止余额、带日期交易所标签覆盖、OFAC 子集与 2026-10-29 集群的冻结前定向流出。数据契约、降级规则与解释边界见 [扩展层看板](docs/expansion-dashboard.md)，组装脚本 `python3 scripts/expansion_overview.py --summary`。

## 快速入口

| 任务 | 入口 |
| --- | --- |
| 启动实时看板 | 双击 `启动审核看板.command`，或运行 `python3 scripts/dashboard.py --live --port 8778 --open` |
| 离线快照浏览 | 运行 `python3 scripts/dashboard.py --port 8778`，打开 <http://127.0.0.1:8778> |
| 检查交付数据（离线，Python 3.10+ 标准库） | `python3 scripts/verify_delivery.py` |
| 运行单元测试（离线，Python 3.10+ 标准库） | `python3 -m unittest discover -s tests -v`（**81 项测试**，数据齐备时全部执行） |
| 复现论文统计与聚类/追踪器审计（离线，Python 3.10+ 标准库） | `python3 scripts/compute_revision_stats.py` · `python3 scripts/analyze_clusters_and_discrepancies.py` |
| 重绘论文图表（离线，需 `matplotlib`、`numpy`） | `python3 scripts/generate_paper_figures.py --lang both` |
| 可选联网复核与重抓（需公网 RPC 端点） | `python3 scripts/verify_delivery.py --online` · `scripts/analyze_contract_targets.py` · `scripts/analyze_ofac_outflows.py` · `scripts/analyze_high_impact_outflows.py` |
| 重建历史与同窗统计 | `python3 scripts/build_study.py` · `python3 scripts/build_aligned_study.py` |
| 验证固定研究层（用固定快照重跑聚类/制裁/tracker/图聚类/敏感性 → overview；不写归档、不引入新事件） | `python3 scripts/verify_analysis.py`（先看计划可加 `--dry-run`；联网步骤自动跳过并列出） |
| 扩展层（Base/Arbitrum、标签、流出、截止余额） | `python3 scripts/import_dune_exchange_outflows.py …` · `python3 scripts/expansion_overview.py --write --summary` |
| TRON 同窗重取复核（需 `TRONGRID_API_KEY`） | `python3 scripts/backfill_tron_usdt.py --start 2024-01-01T00:00:00Z --end 2026-10-01T00:00:00Z --output data/observations/tron-aligned` |
| 解冻后资金去向 / L2 冻结前转出 | [docs/post-unfreeze-flows.md](docs/post-unfreeze-flows.md) |
| 数据源、采集链路与实时/离线边界 | [docs/data-sources-and-pipeline.md](docs/data-sources-and-pipeline.md) |
| 阅读报告 | [英文报告](docs/final-report.html) · [本机交付与答辩](docs/delivery.md) · [项目复检](docs/delivery-review.md) |

固定快照包含 Ethereum 5,970 条及 TRON 10,251 条日志。Binance 披露的一个 Ethereum 钱包匹配到两条冻结日志。解压课程交付包即可从本地快照运行，Python 3.10+ 即可启动。首次增量采集会在自己的本机目录中生成断点。单独从 Git 克隆时，请同时取得交付包中的固定 `data/observations/` 文件。

## 原 Ethereum 归档研究

下方命令适用于原始 Ethereum USDT / USDC 余额、OFAC 和证据审计。原研究记录中的 67 项审计需要其归档输入和批次文件。参见 [数据卡](DATASET.md) 和 [归档复现说明](docs/reproduction.md)。

## 环境

| 项 | 值 |
| --- | --- |
| Python | 3.10+（验证/测试/看板仅需标准库；完整采集见 requirements.txt） |
| 依赖 | `requirements.txt`：web3 8.0.0、pandas 3.1.1、pyarrow 26.0.1、requests 2.34.2、tqdm 4.70.1、python-dotenv 1.2.4 |

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux 把激活命令换成 `source .venv/bin/activate`。所有脚本从仓库根目录运行。

## 配置

### `.env`

放在仓库根目录，已被 `.gitignore` 忽略。模板见 `.env.example`，只有 `ETHEREUM_ARCHIVE_RPC_URL` 必需。

| 变量 | 必需 | 说明 |
| --- | --- | --- |
| `ETHEREUM_ARCHIVE_RPC_URL` | 是 | 归档节点的完整 HTTP 端点，历史 `balanceOf` / `eth_getCode` 只从这里取 |
| `ETHEREUM_RPC_API_KEY` | 否 | provider 单独发放 key 时填写；URL 内已含 key 则留空 |
| `ETHEREUM_ARCHIVE_ENDPOINT_LABEL` | 否 | 端点标签，写入 manifest 与缓存键，默认 `tenderly_mainnet_gateway` |
| `ETHEREUM_REFERENCE_RPC_URLS` | 否 | 交叉核对用的参照端点，逗号分隔，默认 `https://eth.drpc.org`、`https://eth-mainnet.public.blastapi.io` |
| `ETHERSCAN_API_KEY` | 否 | 填入即启用 Etherscan v2 参照端（只服务日志、收据、区块头） |
| `ETHEREUM_REFERENCE_USE_ETHERSCAN` | 否 | 设 `0` 显式停用 Etherscan 参照端 |
| `ETHEREUM_RPC_REQUESTS_PER_SECOND` | 否 | 归档端点配速，默认 `8` |
| `ETHEREUM_ETHERSCAN_REQUESTS_PER_SECOND` | 否 | Etherscan 配速，默认 `3` |
| `EXCHANGE_LABELS_API_URL` / `EXCHANGE_LABELS_API_KEY` | 否 | 带日期的历史交易所标签来源，尚未确定；留空时标签层记 `not_attempted` |
| `OFAC_SDN_BASE_URL` | 否 | OFAC SDN 下载或镜像地址，默认公共下载 |

参照链顺序：`reference:api.etherscan.io` → `reference:eth.drpc.org` → `reference:eth-mainnet.public.blastapi.io`。
端点明确回绝某个方法时，否定结果同样落缓存，重放因此可以完全离线。

### `config/`

| 文件 | 作用 |
| --- | --- |
| `study_scope.json` | 研究期与样本范围决策（`decision_version v1`）：观察期起点 10,274,701、截止区块 26,404,630。核心集与 `--check-scope` 以它为准，命令行边界不一致会拒绝运行 |
| `contracts.json` | 链与代币、6 位小数、代理实现槽位、字节码指纹 → 版本标签（`TetherToken`、`FiatTokenV1`、`FiatTokenV2_2`） |
| `lifecycle_cases.json` | 5 个生命周期案例（`unfreeze`、`destruction`、`tx_scope`、`version_switch`、`unfreeze_usdc`）及其事先声明的预期值 |
| `ofac_advanced.json` | SDN Advanced XML 的解析口径：指定日取实体级 `designation_date`，`precision = day` |
| `exchange_labels.json` | 历史交易所标签注册表。当前 0 个来源、0 条标签，故标签层整体记为不可报告 |

## 目录

```
config/                 研究期决策、合约指纹、案例、标签注册表
data/                   不入库，按 DATASET.md §5 重建
  raw/                  固定日志快照、eth_call 与 RPC 缓存、OFAC 快照
  recon/<batch_id>/     各批次交付表（events / balances / validation / manifest.json …）
  derived/              审计、排除、人工签署等派生表
  samples/              小样本 CSV，供不重跑全量时检查字段
docs/                   定义、数据字典、复现说明、已知问题、ADR
scripts/                采集与重建入口，recon/ 为共用模块
DATASET.md              数据集说明卡
dataset_manifest.json   交付文件的 sha256、行数与批次 id
```

## 运行

`data/` 不在仓库里。全新克隆后先准备输入：

| 输入 | 位置 | 校验 |
| --- | --- | --- |
| 黑名单日志快照（6,060 条，区块 4,634,748–26,404,630） | `data/raw/logs/ethereum_blacklist_logs.json` | `raw_log_sha256 = 10fdb389…c3a1eb` |
| OFAC SDN 快照 | `data/raw/ofac/` | `sdn_manifest.json` 的 `csv_sha256`、`publish_date` |
| 人工核对样本声明（S1–S6） | `data/raw/sample_records.json` | 摘要记入验证 manifest |

其余 RPC 响应按 `query_id` / `probe_id` 落 `data/raw/state_calls/`、`data/raw/chain_probes/`，可离线重放。

按顺序执行主流程：

```bash
python scripts/parse_ofac_advanced.py             # SDN Advanced XML → 地址 / 指定日提取表
python scripts/validate_sample.py --check-scope   # 先验证、后范围决策
python scripts/reconstruct_core.py --workers 10   # 核心事件集：冷跑约 2h15m，缓存齐后约 15 分钟
python scripts/reconstruct_matches.py             # 匹配层与缺失报告（全离线）
python scripts/reconstruct_comparison.py          # 同口径 issuer 比较与敏感性
python scripts/reconstruct_restricted.py          # 受限子样本分析
python scripts/reconstruct_materials.py           # 支撑材料包与措辞审查
python scripts/audit_dataset.py --write           # 67 项契约审计
```

单笔与案例入口，用于核对模板和局部重放：

```bash
python scripts/reconstruct_single_event.py                     # 单笔事件（默认 S1）
python scripts/reconstruct_lifecycle.py --case all             # 5 个案例逐一落到 lc_<case>/
python scripts/validate_sample.py                              # 代表性样本 → vs_<id>/
python scripts/check_cutoff_blacklist.py                       # D2 总体缺口
python scripts/check_signoff.py --validate                     # 26 行人工签署复核
python scripts/build_dataset_manifest.py [--check]             # 生成 / 校验 dataset_manifest.json
```

各入口都支持 `--check`：不联网、不写盘、重算摘要并与交付逐行比对。`--expect-data-digest <hex>`
传入已知摘要可在评审环境直接复核。

| 退出码 | 含义 |
| --- | --- |
| 0 | 通过 |
| 1 | 运行失败（端点不可用、输入缺失、在快照中找不到交易） |
| 2 | 数据摘要与期望不符 |
| 3 | 前置条件未满足或核对表出现 `mismatch`（不写产物） |
| 4 | `--check` 离线复核不一致 |

产物写入 `data/recon/<batch_id>/`，批次 id 由输入摘要派生；换参数或上游摘要变化即换新目录，
脚本从不猜“最新目录”。核心集摘要 `49db21c8…2fd5` / `fdea03ea…7b01`，其余批次见各自 `manifest.json`。

## 复现边界

- `data_digest` 剔除四个抓取时刻字段，同一输入必须同值；`artifact_digest` 是落盘字节摘要，含抓取时刻，
  `--refresh` 后会变。重放不改变记录与余额，只改变取证时刻。
- 原 Ethereum 归档基线批次只覆盖 Ethereum 的 USDT / USDC（`chain_registry` 中 TRON 为 `registered_pending`）；后续扩展的同窗研究版与实时采集看板已完整覆盖 Ethereum（USDT/USDC）与 TRON（USDT）跨链事件，仅 TRON 历史任意区块归档余额因公共节点限制不可用。
- 匹配子集只占全部事件的一小部分（193 / 5,970 事件、94 / 3,753 地址），结论不得外推；
  `unmatched` 不等于“未受制裁”。
- 5 项已登记缺口见 `docs/known-issues.md` §2，完整方法见 `docs/reproduction.md`。

## 许可与引用

链上原始数据来自公开账本；整理、数据字典、分析脚本与报告由项目组完成。本交付包内项目组原创产物**仅限课程评审与非商业学术研究复用**（详见根目录 [`LICENSE`](LICENSE)）；`dashboard/` 中涉及的第三方前端依赖保留其各自原有开源许可。

> PENG Beining, CHANG Juxiao, LI Mingzheng. *Observable Stablecoin Freeze Events: A Reproducible
> Ethereum Dataset with Documented Gaps*. MSBD5017 project, 2026.
