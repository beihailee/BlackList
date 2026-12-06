# v3 变更清单：在队友 v2 交付基础上做了什么

- 版本：**v3.0.0**（2026-11-28）
- 基线：队友 2026-11-24 交付的 **v2**（git 提交 `5a6f83d`，tag `v1.0-final`；110 个文件、+23,649 行）
- 当前：`feat/expansion` 分支，自 `5a6f83d` 起 **23 个提交、62 个文件变更（+8,276 / −77 行）**，其中 **44 个新增、18 个修改**
- v2 交付包 `pj/BlackList_最终交付版.zip`（76,827,872 bytes）**保持不动**，仍是 v2 的冻结快照

## 0. 一句话

v2 已经完成 Ethereum+TRON 的事件、同窗研究、实时采集、论文与基础看板；**v3 补的是"外部世界"这一层**——交易所标签与定向流出、Base/Arbitrum 两条 L2、TRON 独立重取、多名单制裁、法院文书、tracker 双向对账、窗口敏感性与转账图聚类，并把它们全部接入看板与可复现管线。

## 1. 数据接入（新增 5 条数据线）

| 数据 | 规模 | 来源 / 脚本 | 位置 |
| --- | --- | --- | --- |
| 交易所标签 | **9,680 条**（Ethereum 4,392 / Base 3,250 / Arbitrum 2,038；唯一地址 4,729） | Dune `cex.addresses` + `cex.deposit_addresses` → `import_exchange_labels.py` | `data/raw/exchange_labels/` |
| Base / Arbitrum USDC 事件 | Base 529（437 冻 / 92 解）、Arbitrum 521（428 / 93） | Dune 导出 → `import_dune_evm_blacklist.py`；独立重取 `backfill_evm_usdc.py` | `data/observations/{base,arbitrum}/` |
| 2026-10-01 截止余额 | 858 地址、**4,420,207.530755 USDC**（824 个零余额） | Alchemy 归档 `eth_call` → `collect_evm_cutoff_balances.py` | 同上 `cutoff_balances.*` |
| TRON 同窗重取 | **9,013 条**（8,064 加黑 / 949 移除），回执 16/16 match | TronGrid → `backfill_tron_usdt.py` | `data/observations/tron-aligned/` |
| 第二来源复核 | Arbitrum **521/521 逐条一致**；Base 分层抽样 **66/66 一致** | Etherscan V2 + Tenderly → `backfill_evm_usdc.py`、`verify_evm_second_source.py` | `data/observations/expansion/second_source/` |

## 2. 分析扩展（补齐 6 个反馈缺口）

| 分析 | 关键结果 | 脚本 / SQL | 文档 |
| --- | --- | --- | --- |
| 冻结前定向流出（A5/A9/B2） | 集群 1d **17.16%** / 7d 32.67%；剔除 Binance 热钱包 **2.60% / 7.63%**；OFAC 189 起点 1d 0、7d 0 | `import_dune_exchange_outflows.py`、`docs/dune-sql/{ofac,cluster}_exchange_outflow.sql` | `docs/exchange-outflow.md` |
| 窗口敏感性（A11） | OFAC 6h/12h/1d 无流出、30d 仅 **0.0064%**；集群 11.15%→**47.03%**；剔除热钱包 0.15%→15.62% | `analyze_outflow_window_sensitivity.py`、`outflow_window_sensitivity.sql`（execution `01M8EHE2…`） | `docs/outflow-window-sensitivity.md` |
| 多名单制裁（C3） | Ethereum 135/3,753（仅非 OFAC 8）、Base 70（4）、Arbitrum 72（6）、**TRON 908（574 仅非 OFAC）** | `fetch_sanctions_wallets.py`、`compare_sanctions_lists.py` | `docs/sanctions-multi-list.md` |
| 法院文书（C4） | 30 宗 RECAP 案件、38 份文书、122 个地址，**50 个命中冻结表、17 宗案件** | `collect_courtlistener_dockets.py` | `docs/court-dockets.md` |
| Tracker 双向对账（C5） | TronScan 快照 8,365 行；我们 7,128 行被收录（**88.39%**），反向残差 **0**，另有 936 条未被收录 | `collect_tracker_snapshots.py`、`compare_tracker_coverage.py` | `docs/tracker-coverage.md` |
| 转账图聚类（C1） | 20 个共享对手方、**2 簇 / 18 种子**；Lazarus 簇 5/5 纯度 **1.0**；另一簇 0.50（靠 Binance 热钱包串联） | `analyze_wallet_graph.py`、`wallet_graph_shared_counterparties.sql`（execution `01M8EHV2…`） | `docs/wallet-graph-clustering.md` |

## 3. 看板（2026-12-02 重构为 8 个按研究流程组织的页面）

- **信息架构重构**：导航改为「项目总貌 / 数据与验证 / 冻结规模与分布 / 冻结-解冻模式 / 资金流向与外部对照 / 实时监测 / 边界与政策 / 地址检索」，不再按 v2/v3 切块；新增 `OverviewView`（项目总貌）、`DataView`（数据与验证）、`PolicyView`（边界与政策）；Phase 2 已把 L2/TRON/第二来源/TronScan/BlockSec 等验证面板迁入「数据与验证」页（`DataPanels.tsx` + `expansionShared.tsx`）；Phase 3 删除 DeepDives 中与资金流向页重复的「前序流出」tab，详见 `docs/dashboard-ia.md`。
- 原「链上扩展」页（`ExpansionView.tsx`）改名为「资金流向与外部对照」，保留 12 个面板：双链事件与截止余额、月度走势、TRON 重取、第二来源、标签覆盖与重叠、定向流出、窗口敏感性、TronScan 覆盖、多名单制裁、法院文书、转账图聚类、BlockSec 快照。
- **总览页**新增「扩展层快照（2026-11）」面板（10 项指标 + 跳转），首页不再只有旧 KPI。
- `/api/overview` 新增 `expansion` 字段（schema `evm_expansion_overview.v1`），由 `scripts/expansion_overview.py` 组装；**缺失文件按块降级 + warnings**，不插值不补造。
- 新增 22 个 CSV/JSON 下载端点（事件、余额、标签、流出、敏感性、制裁、法院、图聚类等）。
- 修复：固定研究快照缺失时看板**不再拒绝启动**（只告警）；Ethereum 标签重叠因日志无时间恒为 0 的 bug。

## 4. 工程与凭据

| 项 | 内容 |
| --- | --- |
| 脚本 | 新增 **15 个**（`scripts/` 从 38 增到 53），修改 7 个（含 `dashboard.py`、`backfill_evm_usdc.py` 的 3 个参数缺失与 `header_hash` bug 修复） |
| 测试 | 新增 5 个测试文件、**37 项扩展层测试**；全量 **81 项通过、0 跳过**（截至 v3.1.0；此前 64 项） |
| 凭据 | `.env` 增加 `ETHERSCAN_API_KEY`、`TRONGRID_API_KEY`、`TRONSCAN_API_KEY`、`COURTLISTENER_API_TOKEN`；`.env.example` 同步占位 |
| 缓存与限速 | Dune/CourtListener/TronScan 的响应缓存到 `data/raw/`，重跑零 API 消耗；免费额度节流（Etherscan 3/s、CourtListener 5/min、TronScan 分页） |
| 数据版本 | 所有扩展层结果带 **execution id / SHA-256 / 抓取时间**，可回溯到具体快照 |

## 5. 文档（新增 8 份专题 + 6 条 Dune SQL）

- 新增：`docs/v3-changelog.md`（本文件）、`docs/adr/0003-v3-versioning.md`、`docs/expansion-dashboard.md`、`docs/exchange-outflow.md`、`docs/tron-grid-verification.md`、`docs/second-source-verification.md`、`docs/tracker-coverage.md`、`docs/sanctions-multi-list.md`、`docs/court-dockets.md`、`docs/outflow-window-sensitivity.md`、`docs/wallet-graph-clustering.md`、`docs/base-arbitrum-cutoff-balances.md`、`docs/dune-worklog.md`、`docs/dune-trial-plan.md`、`docs/expansion-spike.md`、`docs/handoff-2026-11-27.md`
- Dune SQL：`base_arbitrum_events`、`cex_labels`、`ofac_exchange_outflow`、`cluster_exchange_outflow`、`outflow_window_sensitivity`、`wallet_graph_shared_counterparties`
- 更新：`README.md`、`ARTIFACTS.md`、`docs/known-issues.md`（G-08～G-11）、`docs/delivery.md`

## 6. 关键数字（v3 新增部分）

| 类别 | 数值 |
| --- | --- |
| Base + Arbitrum | 1,050 事件（865 冻 / 185 解）；858 截止地址 / 4,420,207.530755 USDC |
| 交易所标签 | 9,680 条 / 4,729 唯一地址 |
| 定向流出 | 集群 1d 17.16%、剔除热钱包 2.60%；OFAC 1d 0 / 30d 0.0064% |
| 第二来源 | Arbitrum 521/521；Base 66/66（抽样） |
| TronScan 覆盖 | 88.39%（反向残差 0，936 条未收录） |
| 多名单制裁 | TRON 908 命中（574 仅非 OFAC）；EVM 三链 135 / 70 / 72 |
| 法院文书 | 30 宗 / 38 份 / 122 地址 / 50 命中 / 17 案 |
| 图聚类 | 2 簇 / 18 种子；Lazarus 纯度 1.0 |
| TRON 重取 | 9,013 条（8,064/949）；回执 16/16 |

## 7. 没有改动的部分

- **核心研究数据集与论文**：Ethereum 5,970 事件、TRON 10,251 日志、同窗 33 月 13,647 事件、D1/D2、生存分析、IEEE 中英文报告与图表——均未修改。
- **v2 交付包**：`pj/BlackList_最终交付版.zip` 未动。
- **数据策略**：`data/` 仍 `.gitignore`，仓库只存代码/文档/看板构建产物。

## 8. 验证

```bash
cd BlackList_v3
python3 scripts/verify_delivery.py                 # 7/7 PASS
python3 -m unittest discover -s tests -v           # 81 项通过
python3 scripts/expansion_overview.py --summary     # 扩展层各块有数
python3 scripts/dashboard.py --port 8778            # 看板「链上扩展」页
```

复现扩展层的联网脚本与所需凭据见 `README.md` 的「快速入口」表与 `.env.example`。


## 10. tag `v3.0.0` 之后的追加（2026-11-28 → 12-02）

`v3.0.0` 之后又并入 10 个提交，扩展层从"有数"推进到"可解释、可答辩"：

| 主题 | 内容 | 位置 |
| --- | --- | --- |
| 解冻后资金去向 | 515 个以太坊解冻事件、30 天窗：Van Loon 除名批次 8/90 地址转出 189.4 万 USDT，**95.87% 流向交易所、100% 进热钱包**，首次转出中位 **24.66h**；其他队列 1.78%（低于解冻前 7.68%） | `docs/post-unfreeze-flows.md`、`docs/dune-sql/post_unfreeze_outflows.sql` |
| L2 冻结前转出 | 865 个 L2 冻结事件仅 6 个地址冻结前 30 天有转出（Base 3 / Arbitrum 3）；Base 1.49% 流向标签、Arbitrum 0% | 同上 |
| 交易所实体归因 | 集群 30d 份额 47.03%（对照前 30 天 50.15%，−3.12pp）；Binance 热钱包 32.83%（对照 38.52%）、Kraken 充值 1.04%→2.90%、Bitfinex 热 5.23%→6.87% | `docs/exchange-outflow.md` §4、`exchange_outflow_by_entity.sql` |
| 逐日曲线与充值地址身份 | 冻结前 60 天逐日流向；44 个被冻 EVM 地址本身即交易所充值地址（BlockFi 11 / Binance 9 / OKX 5 …） | `docs/exchange-outflow.md` §5 |
| 两跳路径边界 | 3 个种子经 618 个中间地址可达 Binance 充值地址，但路径金额不可相加（重复计数），只报可达性 | `docs/dune-worklog.md` |
| 数据源总览 | API、链×币×事件、匹配、聚类、实时/离线边界汇总 | `docs/data-sources-and-pipeline.md` |
| 工程修复 | provenance 区分"生成/重算/数据截止"；`verify_analysis.py` 一键重跑离线分析（验证可复现，不引入新事件）；实时模式断点起点崩溃修复；时间戳 helper 并入 `recon/observation.py` | `README.md` §运行、`tests/test_verify_analysis.py` |
| 答辩图 | `fig5_l2_multichain_events.png`、`fig6_exchange_side.png` | `docs/figures/` |
| 报告与测试 | 测试 **81 项**（此前 71）；IEEE 中英文报告同步 v3 内容，标记为**草稿**（非提交版） | `docs/final-report-ieee.tex`、`docs/final-report-ieee-cn.tex` |

## 9. 结构性边界（v3 未解决、也不打算硬补）

1. TRON 任意历史区块余额不可得（公开节点只执行最新状态）；
2. 定向流出只统计直接转出，不含经合约/中间地址的间接路径；
3. 热钱包转出含内部运营，集群份额对剔除 Binance 热钱包敏感（1d 17.16% → 2.60%）；
4. Base 第二来源为分层抽样（免费 RPC `eth_getLogs` 区间限制 10–1000 区块）；
5. 图聚类只做一跳共同对手方，且实体标注只覆盖被 OpenSanctions 收录的地址；
6. 同窗 33 个月数据是复核重建（provenance 需在报告中声明）；
7. 原 67 项审计需 `data/raw/`（未随包分发）。

## 11. v3.2.0（2026-12-04）

在 `v3.1.0` 之后又并入 15 个提交，并统一了交付包与版本口径：

| 主题 | 内容 |
| --- | --- |
| 口径纠错 | 修正「剔除 Binance 热钱包种子」的交易所份额聚合 bug：30 天 **89.79% → 15.62%**（对照 17.22%），写入 `docs/exchange-outflow.md` §9 |
| 核心数据再分析 | 用 v3 标签资产重做 v1/v2 核心数据：D1 **97.73%** / D2 **99.39%** 在 EOA；交易所充值地址 D1 0.03% / D2 0.00%；Tornado 合约 **48/49 解冻、中位 959 天**；同日批量覆盖 **94.0%** 的 D1 金额；OFAC 匹配事件 D1 仅 0.012% |
| Dune 离线深度分析 | 10 个导出（136MB）：35 个地址命中 Tornado、**16 个在 2022 制裁后仍有活动**、2026 年 119 次事件；41,584 个对手方中 **82.47% 金额无法归因**；549 个合约含 **49 个 Tornado** |
| L2 跨链发现 | Base/Arbitrum 地址约 **97–98%** 与 Ethereum 冻结地址重叠，**57%** 在 Ethereum 冻结后 1 小时内完成 |
| 看板重构 | 8 页信息架构（项目总貌/数据与验证/冻结规模与分布/冻结-解冻模式/资金流向与外部对照/实时监测/边界与政策/地址检索），去重与共享组件 |
| 工程 | `refresh_analysis.py` → `verify_analysis.py`（验证可复现，默认不写归档）；新增 `analyze_core_with_labels.py`、`analyze_dune_exports.py` |
| 交付 | 新增 `SUBMISSION.md`、`docs/reproducibility.md`、`docs/dashboard-ia.md`；三个交付包（final/code/full）；tag `v3.2.0` |

## 12. v3.2.1（2026-12-06）：发布整理

只做交付形态，不动研究内容：

- 仓库/数据/完整包统一为 `BlackList_v3_repo.zip`、`BlackList_v3_data.zip`、`BlackList_v3_full.zip` 三个产物；
- 助教复现路径改为「clone + 解压数据包」两步，`verify_delivery.py` 7/7、81 项测试、8 页看板均无需 key；
- 校验值统一登记到仓库根 `CHECKSUMS.sha256`；`ARTIFACTS.md` 不再在包内记录自身 SHA（避免自引用）；
- IEEE 论文草稿不随公开仓库/数据包分发，仅保留在完整包与本地；
- README 增加面向评测的 **Grading Quick Start**（clone → 数据包 → 构建 → 测试 → 部署），明确无需 API key。

