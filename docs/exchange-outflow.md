# 冻结前交易所定向流出（Dune 版本，2026-11-27）

本文件记录第一版"冻结前资金是否流向交易所"的实测结果。数据全部来自 Dune MCP/API，查询 SQL 保存在 `docs/dune-sql/`。

## 1. 方法

对每个冻结起点（`freezing` 且真正从 `not_blacklisted` 变为 `blacklisted`）：

1. 在 `tokens.transfers` 中取 `"from" = 冻结地址`、`ethereum` 链、对应 USDT/USDC 合约的转出记录；
2. 窗口：冻结前 1 天 / 7 天（`block_time >= freeze_time - window AND block_time < freeze_time`）；
3. 用 `cex.deposit_addresses`（交易所用户充值地址）和 `cex.addresses`（交易所热/冷钱包）给**对手方**打标签；
4. 前视保护：`consolidation_first_block_time < freeze_time`（充值地址）或 `added_date < freeze_time`（热钱包）；
5. 输出每个事件的 `gross_*_raw`、`labeled_*_raw`（流向标签交易所的金额）、`transfer_count`，再按事件聚合。

## 2. 结果 A：OFAC 匹配的 189 个冻结起点

- 子集：189 个 episode 起点（USDT 95 / USDC 94）
- 1 天窗口：**总流出 0**，流向标签交易所 **0**
- 7 天窗口：**总流出 103.966679 USDT**（仅 1 个事件有转出），流向标签交易所 **0**

> 与既有报告一致：OFAC 匹配的冻结起点在冻结前 24h 基本没有资金移动；7 天也只有一个极小事件。**在这个子集上，"资金提前流向交易所"没有证据。**

## 3. 结果 B：2026-10-29 多地址冻结集群（13 个起点）

| 窗口 | 总流出（USDT/USDC） | 流向标签交易所 | 占比 |
| --- | ---: | ---: | ---: |
| 1 天 | 5,901,011,183.79 | 1,012,861,950.03 | **17.16%** |
| 7 天 | 12,419,182,029.80 | 4,057,673,205.56 | **32.67%** |

- 其中 Binance 热钱包 `0x28c6c06298d514db089934071355e5743bf21d60` 贡献了绝大部分转出与标签命中（37,120 笔转出、31,361 笔 USDC 转出）；
- **剔除该热钱包后**：1 天总流出 3,029,442,837.21，标签流出 78,897,274.55（**2.60%**）；7 天总流出 5,549,422,241.66，标签流出 423,302,887.18（**7.63%**）。

> 解释边界：Binance 热钱包的转出可能包含交易所内部归集/运营动作，不能当作"用户把资金转进交易所"；集群的公开触发原因未知；结果只做描述，不推断规避或执法有效性。

## 4. 标签与覆盖

| 项 | 数值 |
| --- | ---: |
| CEX 热/冷钱包标签 | 9,680 条（Ethereum 4,392 / Base 3,250 / Arbitrum 2,038） |
| 唯一标签地址 | 约 4,729 |
| 标签日期覆盖 | 9,680 / 9,680 有 `added_date` |
| Ethereum 冻结事件与热钱包标签重叠 | 4 事件 / 2 地址 |
| Base/Arbitrum 冻结事件与热钱包标签重叠 | 0 |
| 充值地址表规模（未全量导出，服务端 join） | Ethereum 52,710,339；Base 2,167,966；Arbitrum 6,408,669 |

## 5. 数据与查询

- `dune/ofac_exchange_outflow.sql`（sha256 `bf74058f…16c7fd`）→ `dune/ofac_exchange_outflow.csv`（sha256 `8a8a7e8d…78a3cd`，execution `01M8E8SHNYTJHM4DN040M3CXTW`）
- `dune/cluster_exchange_outflow.sql` → `dune/20261029_cluster_exchange_outflow.csv`（sha256 `77fca2a6…df99e7`，execution `01M8E8P9Q0DZPSCZ0NN3PP4FZV`）
- SQL 副本：`docs/dune-sql/ofac_exchange_outflow.sql`、`docs/dune-sql/cluster_exchange_outflow.sql`
- 原始 CSV 在 `pj/dune/`（不提交 git）；标签汇总在 `config/exchange_labels.summary.json`

## 6. 限制

1. 只算**直接**转给标签地址的金额；经中间地址/合约的间接路径不算。
2. `block_time` 只到秒，无法区分同一秒内转账与冻结的先后；严格版本应使用 `(block_number, tx_index, evt_index)` 与冻结日志位置比较。
3. 交易所热钱包的转出可能包含内部操作，不能解释为用户行为。
4. 充值地址的 `consolidation_first_block_time` 是"首次归集到热钱包"的时间，是可知的最早控制证据；它不是交易所内部记账的准确日期。
5. Dune 数据更新会改变结果；本文件绑定上面的 execution id 与 CSV sha256。

## 4. 按交易所实体归因 + 前 30 天对照（2026-12-01 增补）

聚合份额（「17.16% 流向标签交易所」）回答不了三个问题：钱进了哪家交易所、是充值地址还是热钱包、以及这个比例到底算不算高。新增查询 `docs/dune-sql/exchange_outflow_by_entity.sql`（execution `01M8R585YCFY1FHGA7V7VZXBXH`）解决前两个，并用**冻结前第 31–60 天**作对照窗口回答第三个。

口径：同一批种子；`label_time < freeze_time`；标签来源同时包含 `cex.deposit_addresses`（充值地址）与 `cex.addresses`（热钱包），同一地址优先记充值地址；分母是该队列**全部**种子的同期总流出（含无标签种子），所以份额可与已发布敏感性结果逐位核对。

| 队列 | 30d 份额 | 对照（前 30d） | 差值 | 剔除 Binance 热钱包种子后 | 对照 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2026-10-29 集群 | **47.03%** | 50.15% | −3.12pp | **89.79%** | 91.18% |
| OFAC 匹配起点 | 0.0064% | 0% | +0.006pp | 0.0064% | 0% |

**Top 接收方（30d，占该队列总流出）**

| 交易所 | 类型 | 集群份额 | 对照份额 |
| --- | --- | ---: | ---: |
| Binance | 热钱包 | 32.83% | 38.52% |
| Bitfinex | 热钱包 | 6.87% | 5.23% |
| Kraken | 充值地址 | 2.90% | 1.04% |
| Coinbase | 充值地址 | 0.95% | 0.99% |
| Coinbase Prime | 充值地址 | 0.95% | — |

**解读**：

1. 集群地址的交易所流量在**冻结前 30 天并没有高于前一个 30 天**（47.03% vs 50.15%，−3.12pp）；剔除 Binance 热钱包种子后也在 89.8% vs 91.2% 基本持平。因此不能用「冻结前异常集中到交易所」解释 10-29 集群，只能说明这些地址**长期**高频使用交易所通道。
2. 真正出现相对上升的是 **Kraken 充值地址（1.04% → 2.90%）** 与 **Bitfinex 热钱包（5.23% → 6.87%）**；Binance 热钱包份额反而下降（38.52% → 32.83%）。
3. OFAC 队列 30 天窗口内只有 2 笔、1,650.85 USDT 流向 Binance 热钱包，30d 份额 0.0064%，对照窗口为 0——与敏感性分析结论一致（OFAC 地址在冻结前基本不动）。
4. 与已发布敏感性结果核对：集群 47.0341% 对 47.0341%、OFAC 0.0064% 对 0.0064%，逐一吻合（不一致会在看板报警）。

边界：只算直接转出；热钱包转出含交易所内部归集；`cex.deposit_addresses` 的 `label_time` 用 `consolidation_first_block_time`，早于该时间的充值地址不计；集群公开触发原因未知。

## 5. 逐日曲线（冻结前 60 天，2026-12-01）

`docs/dune-sql/exchange_daily_series.sql`（execution 见 `data/observations/expansion/exchange_daily_series.meta.json`）把窗口拆到**按日、按冻结当天对齐**（`day=-1` 为冻结前 24 小时），并按交易所实体 × 钱包类型累计。

2026-10-29 集群（含 / 剔除 Binance 热钱包种子）：

| 冻结前 | 1 天 | 3 天 | 7 天 | 14 天 | 30 天 | 60 天 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 份额（含热钱包） | 53.8% | 43.6% | 54.4% | 49.1% | 51.7% | 89.0% |
| 份额（剔除热钱包） | 7.7% | 19.5% | 20.5% | 16.0% | 19.0% | — |

曲线没有出现"临冻结前突然冲向交易所"的脉冲：含热钱包口径在 44%–54% 之间波动，剔除后更低。这与 A11 窗口敏感性、以及第 4 节的前 30 天对照结论一致。
（60 天点的 89% 是单日小样本，不应单独解读。）

## 6. 充值地址标签回导（2026-12-01）

旧标签表只导出 `cex.addresses`（热钱包），于是"冻结地址本身就是交易所地址"只命中 **2 个**。新增 `docs/dune-sql/deposit_label_export.sql` 把 `cex.deposit_addresses` 中与项目相关的子集导出（不导 5,270 万全量）：

- **冻结过的 EVM 地址中有 44 个本身是交易所充值地址**（Ethereum 44；Base/Arbitrum 0），实体分布：BlockFi 11、Binance 9、OKX 5、Bittrex 2、Coinmetro 2、KuCoin 2……
- 这些地址的标签时间多数早于冻结（如 Binance 2019-07-03、2023-06-15），说明它们是交易所长期使用的充值地址，被冻结意味着**交易所基础设施本身被列入黑名单**（或其充值地址被用于涉案资金流转）。
- 另导出 **9,558 个种子对手方充值地址**，供本地图聚类、标签重叠与人工复核使用（`data/observations/expansion/deposit_labels.csv`）。

看板「冻结前 60 天逐日流向与冻结地址的充值地址身份」面板同时展示曲线与上述 44 个地址的实体分布。
