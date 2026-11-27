# 同窗稳定币黑名单研究数据集

研究窗口从 **2024-01-01 00:00:00 UTC（含）** 到 **2026-10-01 00:00:00 UTC（不含）**，共 33 个完整月份。事件表记录 Ethereum USDT、Ethereum USDC 和 TRON USDT 的逐笔加黑、移除和可观测销毁事件。金额对照使用两条链上相同的 Tether USDT 事件。期末表也包含观察期开始前已有加黑记录的地址，以保留期初状态。

## 结果与覆盖

| 统计对象 | Ethereum USDT | TRON USDT |
| --- | ---: | ---: |
| 加黑日志 | 1,891 | 8,064 |
| 移除日志 | 294 | 949 |
| 销毁日志 | 619 | 920 |
| 合约日志记录的销毁额 | 653,523,838.340815 USDT | 562,821,274.844455 USDT |
| 按保留事件推定期末仍被加黑 | 2,788 个地址 | 7,697 个地址 |
| 期末余额经历史合约状态核验 | 2,788 / 2,788 | 0 / 7,697 |
| 已核验地址期末 USDT 合计 | 857,919,839.511557 USDT | 缺少归档状态 |

Ethereum USDC 的 689 条加黑和 221 条移除也保留在事件表。数据集共 **13,647 条事件、99 条月度汇总（33 月 × 3 个链币组合）、11,786 条期末地址记录**。期末表含被加黑后又移除的地址，以便复核状态转移。

Ethereum 期末块为 26,093,737，区块时间 2026-09-30 23:59:59 UTC。TRON 期末块为 86,713,408，区块时间同日 23:59:57 UTC。原始证据记录了两链窗口开始、结束前后的区块与哈希。Ethereum 的候选地址逐一执行 `getBlackListStatus` 和 `balanceOf`，两个归档 RPC 的历史读数一致。另有一个跨区块对照地址，在固定期末块返回未加黑，在后来发生加黑的区块返回已加黑。两家 RPC 的对照请求和结果均随包保存。TRON 的公开 `eth_call` 只执行最新合约状态，因此保留按事件推定的状态，历史余额记为缺失。 [TRON 合约读取接口](https://developers.tron.network/reference/eth_call)

销毁额直接读取 `DestroyedBlackFunds` 事件中的整数金额。Ethereum 的销毁金额用固定日志和提供的早期重建表交叉核对。TRON 按 33 个月重新读取已确认的销毁日志，并对分布于观察期的 5 条记录核实交易回执，日志和回执均来自 TronGrid。销毁不会自动解除黑名单状态。销毁金额衡量期间发生的资金销毁，期末余额衡量固定区块的剩余持仓，两者各有独立字段。 [TRON USDT 已部署合约分析](https://www.fsa.go.jp/policy/bgin/ResearchPaper_dtc_en.pdf)

## 余额与外部标签

- Ethereum 的加黑行保存随附归档重建表给出的**加黑区块末余额**。区块内其他操作可能改变该值，因此按块末口径标记。
- TRON 的 8,064 条加黑日志中，TronScan 提供 7,129 条金额记录，另一个公开索引提供 7,477 条。两个来源同时有值的 6,555 条中，5,481 条数值相同，1,074 条不同。两者均通过同链 USDT、交易哈希及目标地址联结，值分别保存。索引文档未提供逐笔的历史状态证明。金额一致只说明索引数值一致，主图不以这些金额估算全链冻结存量。 [TronScan 索引字段](https://docs.tronscan.org/en/api/deep-analysis/blacklist) · [另一索引的取值和覆盖说明](https://usdt.lawyer/methodology)
- 标签字段来自随附的扫描整理数据，按同链、同地址判定是否重合。它不代表发行人执行动作的原因。原始 TRON Parquet 的 `contract` 列误填了地址，正式事件使用项目中已按 USDT 合约筛选的 TronGrid 固定快照，补采销毁也限定在同一合约。
- 事件分母是留存的可观测记录。Ethereum 全窗口的主键和事件类型与两个保留输入逐笔一致。TRON 加黑、移除沿用固定采集快照，销毁按月重采。完整性口径按数据源描述，超出索引保留范围的事件没有数据。

## 字段与文件

| 文件 | 粒度和字段 |
| --- | --- |
| `events.csv` | 一条合约日志一行。主键为 `chain + transaction_hash + log_index`。含代币、合约、UTC 区块时间、事件类型及地址。原始金额以最小单位保存，六位小数。空值与字符串 `0` 含义不同。 |
| `monthly.csv` | 一个 UTC 月、链和代币一行。含日志数、去重地址数、销毁金额、加黑区块末余额的覆盖、索引金额观察数和一致或不同的行数。 |
| `cutoff_addresses.csv` | 每链每个曾加黑的 USDT 地址一行。包括末次有效状态变更、事件推定状态、历史合约核验状态及期末金额。若同块的先后无法判定，状态显式记为不确定。 |
| `summary.json` | 看板的同窗趋势、销毁额、截止区块与余额覆盖。 |
| `manifest.json` | 固定窗口、派生表和输入的 SHA-256。 |
| `inputs/` | 边界区块、供方数据的保留投影与来源摘要、TRON 33 个月的原始销毁日志页、回执样本、两个历史金额索引快照及 Ethereum 双源归档查询记录。 |

主要金额字段为 `destroyed_raw`、`block_end_balance_raw`、`tronscan_amount_raw`、`secondary_index_amount_raw` 和 `cutoff_balance_raw`。金额证据可为 `onchain_burn_payload`、`two_values_agree`、`two_values_differ`、`one_value`、`unavailable`、`ambiguous_index_join` 或 `not_applicable`。两索引叠加时出现不唯一匹配的行不会被填入金额。

## 离线复现

在项目根目录运行 Python 3.10+：

```bash
python3 scripts/verify_delivery.py
python3 scripts/build_aligned_study.py
```

验证命令用固定输入写入临时目录，并核对表、摘要和清单逐字节一致。重建和验证不需要联网。联网从原始来源取回数据时，可用 `scripts/collect_aligned_history.py` 获取区块和 TRON 销毁页，`scripts/collect_aligned_eth_balances.py` 恢复 Ethereum 分批归档状态；从随附 Parquet 重新生成输入投影时用 `scripts/import_aligned_study_inputs.py --source ../data`，该导入步骤需要 PyArrow。原始响应和当前版本的 SHA-256 已保留，在线源的未来版本可能有变化。
