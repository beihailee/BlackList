# Dune 试用到期前的离线导出（2026-12-02）

背景：Dune 的 7 天试用将在 2026-12-02 到期。为避免试用结束后无法再查询，提前导出以下离线数据集；
所有文件在 `data/raw/dune-exports/`（`data/` 不入 git，但随交付包分发），每个文件都有
`*.meta.json` 记录 execution ID、SQL SHA-256 与导出时间，`manifest.json` 为总清单。

## 1. 导出了什么

| 文件 | 行数 | 大小 | Dune 查询 | 用途 |
| --- | ---: | ---: | --- | --- |
| `labels_for_project_addresses.csv` | 4,796 | 0.36 MB | `export_labels_for_project_addresses.sql` | 我们 4,796 个 EVM 冻结地址/种子的 Dune 标签（名称、类别），其中 **90 个地址有名称**（Gnosis Safe、dYdX 等 15 类） |
| `prefreeze_counterparties.csv` | 41,591 | 6.0 MB | `export_prefreeze_counterparties.sql` | 冻结前 30 天**全部**对手方（不限标签，单笔 ≥100 USDT/USDC），带 Dune 标签、金额、笔数、首末时间 |
| `tornado_interactions.csv` | 31 | 0.01 MB | `export_tornado_interactions.sql` | 105 个种子与 Tornado Cash 的存取交互（5 个种子命中：30 条 OFAC 队列 + 1 条集群） |
| `tornado_all_project_addresses.csv` | 2,291 | 0.44 MB | `export_tornado_all_project_addresses.sql` | 全部项目 Ethereum 地址（3,753 个冻结地址 + 种子）的 Tornado 交互原始记录 |
| `tornado_full_history.csv` | 614,196 | 134 MB | `export_tornado_full_history.sql` | **Tornado Cash 全量存取记录**（2019-12 → 2026-11），可在试用结束后离线匹配任意地址 |
| `contract_mapping.csv` | 549 | 0.05 MB | `export_contract_mapping.sql` | 项目 Ethereum 地址的合约归属：**549 个是合约**，涉及 54 个项目；其中 **Tornado Cash 49 个**、1inch 11、Uniswap 5、Lido 2 |
| `seed_counterparty_labels.csv` | 2,526 | 0.19 MB | `export_seed_counterparty_labels.sql` | 202 个种子对手方的交易所充值标签与 Dune 标签：**2,352 个对手方是充值地址**（Revolut 523、Coinbase 338、Kraken 236、Bybit 180…），另有 174 个 Dune 标签（DEX 107、Custody 42、CEX 22） |
| `cex_labels_ethereum.csv` | 441 | 0.03 MB | `export_cex_labels_ethereum.sql` | Dune 的 Ethereum 交易所地址表（比 `cex.addresses` 导出的 9,680 条更精简，可作交叉补充） |
| `bridge_labels_ethereum.csv` | 128 | 0.01 MB | `export_bridge_labels_ethereum.sql` | Ethereum 跨链桥地址标签（128 条，含 0x、Hop、Across 等） |
| `owner_details.csv` | 7,692 | 0.74 MB | `export_owner_details.sql` | Dune 标签项目元数据全量：名称、类别、国家、官网；**含诈骗/钓鱼类别**（如 `Fake adidasphase3.com`、`Social Engineering Scams`） |

## 2. 这些数据能支撑哪些分析

1. **地址画像与类别**（labels）：把冻结地址/对手方分成 CEX、DEX、托管、桥、合约等类别；例如
   对手方标签里 `sushiswap` 96 次、`Gnosis Safe` 42 次、`Uniswap` 9 次，类别分布
   DEX 107 / Custody 42 / CEX 22 / Bridge 1。
2. **资金去向全景**（prefreeze_counterparties）：不再局限于"带标签的交易所"，可以看
   所有 ≥100 USDT 的对手方（DEX、桥、其他地址），补上"直接转出只覆盖 CEX"的短板。
3. **混币器使用**（tornado）：5 个种子（4 个 OFAC 队列、1 个 10-29 集群的 Binance 热钱包）
   在 2019–2022 年有 Tornado 存取记录；全量历史可用于新地址的离线匹配与"冻结前是否经过混币器"分析。
4. **合约归属**（contract_mapping）：我们冻结的 Ethereum 地址里 549 个是合约，其中
   **49 个是 Tornado Cash 合约**（池子/路由），11 个 1inch、5 个 Uniswap、2 个 Lido——
   发行方确实把「基础设施合约」本身列入了黑名单，而不只是个人地址。
5. **对手方身份补充**（seed_counterparty_labels）：种子对手方里 **2,352 个是交易所充值地址**（Revolut 523、Coinbase 338、Kraken 236、Bybit 180、Crypto.com 172、WhiteBIT 137…），说明这些种子长期与零售用户/充值地址往来；另有 174 个 Dune 标签（DEX 107、托管 42、CEX 22、桥 1）。
6. **诈骗/钓鱼标签**（owner_details）：7,692 个项目里包含 `Social Engineering Scams` 等类别，可离线给地址打"诈骗相关"标签。
7. **离线复算**：试用结束后，上述 CSV 仍可用 Python/pandas 读取，无需再调用 Dune。

## 3. 数据质量与解释注意

- **零地址与合约地址**：`tornado_*` 里 `recipient = 0x000…0` 的行（775 条）是解码表的缺值，
  不代表零地址参与；`0x8589…`、`0x77fc…` 等高频地址是 Tornado 的 router/relayer 合约，
  命中它们是"合约活动"而非"个人使用"，分析时需先区分 EOA 与合约（可用 `labels` 或 `eth_getCode`）。
- **标签覆盖有限**：4,796 个地址里只有 90 个有 Dune 标签；无标签不等于无类别。
- **静态快照**：导出是 2026-12-02 的快照，之后 Dune 若更新标签不会反映到本地。
- **金额口径**：`prefreeze_counterparties` 只统计 30 天窗口、单笔 ≥100 USDT/USDC 的转出，
  且剔除了 Binance 热钱包种子；完整口径见 `docs/exchange-outflow.md`。

## 4. 没有导出、以及原因

| 候选 | 原因 |
| --- | --- |
| `stablecoins_tron.balances` / `stablecoins_tron.transfers` | 本账号下为 private，不可用 |
| `tron.transfers` | 表不存在 |
| `tron.logs`（TRON 转账重建） | 单日 USDT Transfer ≈250 万条，扫描成本过高 |
| `cex.deposit_addresses` 全量 | Ethereum 约 5,270 万行，无法整体导出；已导出与项目相关子集（`deposit_labels.csv`） |
| `labels.owner_addresses` 全量 | Ethereum 202 万 / Base 1,890 万 / Arbitrum 66 万行；尝试导出“有名称标签”时被 **HTTP 402 单次读取额度限制**拦下，只导出了项目地址子集与对手方子集 |
| 跨链桥转账（bridge flows） | 未找到可用的 spell 表名，未导出 |
| `dex.trades` 全量 | 体量大且与现有问题重叠度低，未导出 |

## 5. 复现方式

```bash
cd BlackList_v3
# 需要 DUNE_API_KEY（试用期内有效）
python3 scripts/fetch_dune_sql.py --sql-file docs/dune-sql/export_labels_for_project_addresses.sql \
  --output data/raw/dune-exports/labels_for_project_addresses.csv
```

离线读取示例：

```python
import pandas as pd
cp = pd.read_csv("data/raw/dune-exports/prefreeze_counterparties.csv")
tornado = pd.read_csv("data/raw/dune-exports/tornado_full_history.csv")
addr = "0x…".lower()
tornado[(tornado.actor == addr) | (tornado.recipient == addr)]
```
