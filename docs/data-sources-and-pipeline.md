# 数据源、采集链路与实时/离线边界

汇总日期：2026-11-28 · 对应版本：`BlackList_v3`（tag `v3.0.0`）

本文回答五个问题：注册了哪些 API、在哪几条链采什么币的什么事件、交易所数据怎么匹配、聚类等深度分析怎么做、链下与外源黑名单怎么对照，以及实时更新与离线边界。

## 1. 注册的 API 与用途

| # | 服务 | 凭据位置 | 采集/用途 | 关键限制 | 产物 |
| --- | --- | --- | --- | --- | --- |
| 1 | **Etherscan V2** | `.env` `ETHERSCAN_API_KEY` | Base / Arbitrum USDC 黑名单日志回填；Arbitrum 第二来源全量复核 | 免费 3 req/s、100k/day；Base 需付费档，所以 Base 事件主用 Dune、Etherscan 仅复核 | `data/observations/expansion/second_source/` |
| 2 | **Dune** | `~/.dsh/.credentials.yaml` `refs.DUNE_API_KEY`（不写仓库） | 交易所标签、Base/Arbitrum 事件、Ethereum 冻结前定向流出、6 窗口敏感性、转账图共同对手方 | 按查询计费；结果带 query id + execution id + SQL SHA-256 | `data/raw/exchange_labels/`、`data/observations/{base,arbitrum}/`、`data/observations/expansion/*.csv` |
| 3 | **TronGrid** | `.env` `TRONGRID_API_KEY`（`TRON_API_URL` 可覆盖域名） | TRON USDT 全量历史回填、同窗重取、实时增量 | 免费档 events 端点突发易 429；已做 2.5s 分页 + 20s×4 重试 | `data/observations/tron/`、`tron-aligned/`、`tron-live/` |
| 4 | **TronScan** | `.env` `TRONSCAN_API_KEY` | 第三方黑名单 tracker 快照（覆盖对照） | 免费档分页 `limit=100&start`；100 条/页 | `data/observations/trackers/tronscan_blacklist_*.json` |
| 5 | **CourtListener** | `.env` `COURTLISTENER_API_TOKEN` | RECAP 司法文书枚举 + PDF 地址抽取 | 免费 5 req/min、50/h、125/day；磁盘缓存 | `data/raw/courtlistener/`、`data/observations/expansion/court_dockets.json` |
| 6 | **Alchemy** | `.env` `ETHEREUM_ARCHIVE_RPC_URL` / `BASE_RPC_URL` / `ARBITRUM_RPC_URL` | 归档 `eth_call`（期末余额）、`eth_getCode`（合约分类）、RPC 兜底 | 免费档 `eth_getLogs` 区间极小（连 10 区块都拒），只用于 call/code | 截止余额、合约目标分类 |
| — | **OpenSanctions** | 无需 key（公开下载） | 多名单受制裁钱包快照（383.6 MB FTM JSONL） | 无配额；快照需固定 SHA | `data/raw/sanctions/` |
| — | **Tenderly / drpc / publicnode / MEV Blocker** | 无注册（公共端点） | 实时双源核对、第二来源复核、余额抽查 | 免费公共端点限制差异大（见 §7） | 实时事件、复核结果 |
| — | **BlockSec** | 无注册（公开页面 API） | USDT/USDC freeze tracker 快照 | 公开接口，仅取快照对照 | `data/observations/trackers/blocksec_*.json` |

> `EXCHANGE_LABELS_API_URL/KEY` 是早期占位，最终标签走 Dune，未使用。

## 2. 链 × 币 × 事件

| 链 | 币 | 合约 | 监听事件 | 数据窗口 | 规模 |
| --- | --- | --- | --- | --- | --- |
| **Ethereum** | USDT | `0xdAC17F958D2ee523a2206206994597C13D831ec7` | `AddedBlackList`（冻结）、`RemovedBlackList`（解冻）、`DestroyedBlackList`（销毁） | 2020-06-16 → 2026-11-27（滚动归档，含 live） | 6,024 条（含 54 条 live） |
| **Ethereum** | USDC | `0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48` | `Blacklisted`、`UnBlacklisted` | 同上 | 含在上面 |
| **TRON** | USDT | `TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t` | `AddedBlackList`、`RemovedBlackList` | 2020-06-26 → 2026-11-12（历史回填）；实时至 2026-11-27 | 10,251 + 221 条 live |
| **Base** | USDC | `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` | `Blacklisted`、`UnBlacklisted` | 2024-02-06 → 2026-09-30 | 529 条（437 冻 / 92 解） |
| **Arbitrum** | USDC | `0xaf88d065e77c8cC2239327C5EDb3A432268e5831` | `Blacklisted`、`UnBlacklisted` | 2024-02-06 → 2026-09-30 | 521 条（428 / 93） |

- 统一字段：`chain, token, event_type, transaction_hash, log_index, block_number, address, contract`，以太坊另带 `block_timestamp` 与冻结时余额 `observed_balance_raw`。
- 同窗研究集（论文口径）：**2024-01-01 → 2026-10-01（不含）**，33 个完整月，Ethereum + TRON 共 **13,647 条**。
- 期末余额：Ethereum 2,788 个仍冻结地址（双归档核验，857,919,839.51 USDT）；Base + Arbitrum 858 个地址、4,420,207.53 USDC（824 个零余额）；TRON 只有状态推定、**历史余额不可得**。

## 3. 交易所数据怎么匹配

**标签表**（Dune `cex.addresses` 导出）：**9,680 条**带日期标签，Ethereum 4,392 / Base 3,250 / Arbitrum 2,038，唯一地址 4,729。字段：`entity, address, label_date, wallet_type, source`。

**匹配规则**：
1. 地址精确匹配（TRON 先 hex → Base58Check，已用 `TR7NH…` 验证）；
2. 只用 `label_date < 事件时间` 的标签参与主分析（同日标签进敏感性，避免"先冻结后打标"的时间倒置）；
3. 标签区分热/冷钱包与充值地址（`wallet_type`）。

**两个用途**：

| 用途 | 做法 | 结果 |
| --- | --- | --- |
| **冻结事件 ∩ 标签地址** | 把冻结地址与标签表求交 | Ethereum 3 次冻结、2 个地址（含 1 个未解冻） |
| **冻结前定向流出** | Dune 扫 `from = 冻结地址` 的 USDT/USDC 转账，按 6h/12h/1d/3d/7d/30d 聚合，份额 = 流向标签地址金额 ÷ 同期总流出 | 10-29 集群 1d **17.16%**（剔除 Binance 热钱包 `0x28c6…` 后 **2.60%**）；OFAC 189 起点 1d 为 0、30d 仅 **0.0064%** |

**边界**：只算直接转出（不含经合约/中间地址）；热钱包转出含交易所内部归集，因此同时给出"剔除热钱包"对照；`cex.deposit_addresses`（Ethereum 5,270 万行）只做服务端 join，未全量导出。

## 4. 聚类与深度分析

| 分析 | 方法 | 关键结果 |
| --- | --- | --- |
| **批量/时间聚类** | 同区块、同秒、同 UTC 日、1 小时 burst 分组，统计多地址批次占比 | Ethereum USDT 冻结 **91.81%** 多地址同日、USDC **90.7%**、TRON **98.77%**；同区块占比 24.26% / 15.39% / 34.38% |
| **跨发行人双冻** | 同一地址同时出现在 Tether 与 Circle 黑名单 | **329 个**双冻地址；24.01% 在 24h 内先后发生；Tether 先手 12.46% |
| **合约目标分类** | 3,779 个 Ethereum 地址逐个 `eth_getCode` | **17.78%** 是智能合约，但只占期末资金约 **0.6%**（发行人极少冻大型 DeFi 池/桥） |
| **转账图聚类**（C1） | 105 个冻结种子 × 冻结前 7 天直接对手方，共享对手方 ≥2 用并查集连通；OpenSanctions 持有人实体算纯度 | 剔除 Binance 热钱包后 **20 个共享对手方、2 簇 / 18 种子**；Lazarus 簇 5/5、纯度 **1.0**；另一簇 13 成员纯度 0.50（靠 Binance 热钱包串联） |
| **生存/期末** | Kaplan-Meier、RMST、Wilson CI、D1→D2 分解、集中度 | 期末 2,788 地址仍冻结；Top 集中度与发行人对比见深度页 |

## 5. 链下事件采集与对照

| 对照 | 来源 | 结果 |
| --- | --- | --- |
| **司法文书** | CourtListener RECAP，4 组固定查询（stablecoin forfeiture / Tether blacklist / Circle freeze / Tornado sanctions），PDF 抽地址 | **30 宗 docket、38 份文书、122 个地址，50 个命中我们的冻结表（17 宗案件）** |
| **DOJ/法院 filing 表** | 人工整理的 6 宗案件 | 与冻结时间线对照（Tornado、Bitfinex 等） |
| **TRON 同窗重取** | TronGrid 重新拉 2024-01→2026-10 | **9,013 条（8,064 冻 / 949 解）**，与 v2 文档逐项一致；回执 16/16 match |
| **第二来源复核** | Arbitrum 用 Etherscan V2 全量重取；Base 用 Tenderly 分层抽样 | Arbitrum **521/521** 逐条一致；Base **66/66** 抽样一致 |
| **Tracker 覆盖** | TronScan 黑名单快照（8,365 行）与我们 8,064 条加黑事件按 tx hash 双向对账 | 我们 **7,128 条被收录（88.39%）**，反向残差 **0**，另有 936 条它未收录（2026 年降至 80.21%） |
| **BlockSec 快照** | 公开 API 快照 | 作为第二 tracker 的描述性对照（数量级一致，口径不同） |

## 6. 外源黑名单监控对比

**OpenSanctions 聚合快照**：1,183 个加密钱包（US OFAC SDN 490、IL MOD 702、UK FCDO 55、JP MOF 9、FR Trésor 3），地址级匹配我们的冻结表：

| 链 | 命中总数 | 其中仅非 OFAC 名单 |
| --- | ---: | ---: |
| Ethereum | 135 / 3,753 | 8 |
| Base | 70 / 526 | 4 |
| Arbitrum | 72 / 517 | 6 |
| TRON | **908 / 8,106** | **574**（主要 IL MOD 反恐融资） |

- 结论：**只看 OFAC 会漏掉 574 个 TRON 地址**；IL MOD 属政府限制/扣押名单，不等同 OFAC 制裁，报告中只做描述。
- 另外用 OFAC SDN Advanced XML 取**实体级指定日期**（不是地址级），供 timing-gap 分析。
- 持有人实体名（`holder_caption`）用于图聚类纯度校验（Lazarus 5/5）。

## 7. 实时更新链路

```
dashboard.py --live
 ├─ monitor_ethereum.py   (每 120s)
 │    双端点取 finalized 区块 → 逐段比 block hash / tx / log / contract / topic / data
 │    一致才写事件；SQLite settings(start, next) 断点；chunk 默认 2000（当前 drpc 参照=100）
 └─ monitor_tron.py       (每 120s)
      solidified block → events 分页（2.5s pace）→ 逐条 receipt 校验 → SQLite cursor(start_ms, next_ms)
```

- **看板读取**：`/api/overview` 每次请求调用 `build_merged(write=False)`，把归档快照与实时输出**在内存里**合并；`/merged-live-events.csv` 同样动态生成。所以不跑归档也能看到新事件。
- **落盘**：`merge_live_archive.py --write` 才会更新 `archive/merged_events.csv` 与 `rolling_checkpoint.json`（16,496 条 / live 275）。
- **研究层（固定）**：分析结论锚定在同窗（2024-01-01 → 2026-10-01），**不随实时事件更新**；`verify_analysis.py` 只用固定快照重跑 6 步（聚类→制裁→tracker→图聚类→敏感性→overview）做可复现性检查（默认不写归档；`--merge` 才把 live 并入归档），联网步骤自动跳过并列出。
- **时间戳**：`generated_at_utc`（首次生成）/ `refreshed_at_utc`（重算）/ `data_as_of_utc`（输入数据截至）。

## 8. 离线边界（必须写进报告）

1. **固定快照**：所有研究数字锚定在固定文件 + SHA-256 + execution id；`data/raw/` 不随交付包分发，原始快照需重抓。
2. **分析层截止**：制裁匹配 / tracker 对账 **2026-09-30**；图聚类 / 窗口敏感性 **2026-10-29**；Ethereum 研究日志 **2026-11-13**；滚动归档 **2026-11-27**。
3. **TRON 历史余额不可得**：公开节点只执行最新合约状态，期末余额只有事件推定状态。
4. **Base 第二来源是抽样**（免费 RPC 区间限制），Arbitrum 才是全量双源。
5. **定向流出只算直接转出**，不含间接路径；热钱包语义未拆分。
6. **实时依赖**：机器常开 + 外网 + 免费额度（drpc 100 区块/次、TronGrid events 易 429）；不是公开服务。
7. **live 事件不进研究层（设计约定）**：新冻结地址只进滚动归档与监测视图，不进入聚类/标签覆盖/制裁命中等研究结论；研究数字固定在同窗快照。

## 9. 常用命令

```bash
cd BlackList_v3
python3 scripts/dashboard.py --port 8778                  # 离线看板
python3 scripts/dashboard.py --live --port 8778 --open     # 实时采集 + 看板
python3 scripts/merge_live_archive.py --write              # 实时事件落盘到归档
python3 scripts/verify_analysis.py                         # 验证研究层可复现（不改数据）
python3 scripts/verify_delivery.py                         # 交付核验（7/7）
python3 -m unittest discover -s tests                      # 77 项测试
```

相关专题：`docs/tron-grid-verification.md`、`second-source-verification.md`、`tracker-coverage.md`、`sanctions-multi-list.md`、`court-dockets.md`、`outflow-window-sensitivity.md`、`wallet-graph-clustering.md`、`exchange-outflow.md`、`expansion-dashboard.md`。
