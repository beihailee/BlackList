# 扩展层看板：Base / Arbitrum 事件、交易所标签、定向流出与截止余额

本文件说明 2026-11 扩展层如何接入本地看板（`scripts/dashboard.py` + `dashboard/`），以及每块数据的口径、来源与降级规则。研究窗口、核心事件表与原有审计口径不变；扩展层是独立叠加层，任何结论都必须声明链、代币与窗口。

## 1. 数据契约

`GET /api/overview` 新增顶层字段 `expansion`（schema `evm_expansion_overview.v1`），由 `scripts/expansion_overview.py` 组装。结构：

| 字段 | 内容 |
| --- | --- |
| `chains.base` / `chains.arbitrum` | 事件数、加黑/移除、唯一地址、区块与时间范围、月度序列、截止余额块、完整性校验、Dune execution id |
| `totals` | 两条 L2 的事件/地址/截止余额合计（不含 Ethereum） |
| `exchange_labels` | 带日期 CEX 标签的数量、按链/实体分布、与冻结事件的重叠、标签日期规则、文件摘要 |
| `outflows` | OFAC 匹配起点与 2026-10-29 集群的 1 天/7 天流出、剔除热钱包口径、逐事件明细、执行 ID |
| `tracker_cross_check` | BlockSec USDT/USDC 固定快照的 chain_id 分布（仅最近 100 条，不可与全量直接比较） |
| `tron_crosscheck` | TronGrid 重取的同窗 TRON USDT 事件（9,013 条）、回执抽样、窗口覆盖与文档基准对照（`config/aligned_study_reference.json`） |
| `second_source` | 第二提供方复核：Arbitrum 经 Etherscan V2 全量 521/521 一致、Base 经 Tenderly 分层抽样 66/66 一致；含方式、提供方、缺失/差异数与限制说明 |
| `tracker_coverage` | TronScan 固定快照的双向覆盖：我们 8,064 加黑中 7,128 被收录（88.39%）、追踪器窗口内 7,128 行全部在我们表内（反方向 0）、按年拆解 |
| `sanctions_multi_list` | OpenSanctions 聚合快照的地址级多名单匹配：每链命中数、OFAC 与非 OFAC 分解（TRON 574 条仅非 OFAC） |
| `court_dockets` | CourtListener RECAP 系统枚举：30 宗案件、38 份文书、122 个地址，50 个命中冻结表（17 宗案件），含逐案文书与匹配数 |
| `outflow_sensitivity` | 冻结前 6h/12h/1d/3d/7d/30d 窗口的标签交易所份额：OFAC 恒近零、集群 11.15%→47.03%、剔除热钱包 0.15%→15.62% |
| `exchange_entities` | 冻结前 30 天定向流出按交易所实体 × 钱包类型拆分，含前 30 天对照与「与已发布 30d 份额核对」 |
| `post_unfreeze` | 解冻后 30 天资金去向（含 Van Loon 除名批次）与解冻前对照 |
| `l2_prefreeze` | Base/Arbitrum 冻结前 30 天 USDC 转出（L2 标签首次参与分析） |
| `wallet_graph` | 共同对手方图聚类：20 个共享对手方、2 簇/18 种子、Lazarus 簇纯度 1.0，含每簇成员、对手方标签与剔除的热钱包种子 |
| `sources` | 每个输入文件的路径、是否存在、实际 SHA-256 |
| `warnings` | 缺失文件或摘要不一致的可读提示 |

新增静态下载端点：`/base-events.csv`、`/arbitrum-events.csv`、`/base-cutoff-balances.csv`、`/arbitrum-cutoff-balances.csv`、`/exchange-labels.csv`、`/exchange-outflows.csv`、`/expansion-overview.json`、`/tron-aligned-events.csv`、`/tron-receipt-sample.csv`、`/tron-aligned-summary.json`、`/second-source-differences.csv`、`/second-source-comparison.json`、`/tracker-coverage.json`、`/tracker-coverage-evidence.csv`、`/sanctions-multi-list.json`、`/sanctions-multi-list-matches.csv`、`/court-dockets.json`、`/court-docket-addresses.csv`、`/outflow-sensitivity.json`、`/outflow-sensitivity.csv`、`/wallet-graph.json`、`/wallet-graph-edges.csv`。

## 2. 数据来源与生成顺序

```bash
# 1) Dune 标签（已有）→ data/raw/exchange_labels/
python3 scripts/import_exchange_labels.py --input ../dune/cex_addresses.csv \
  --source-name dune_cex_addresses_2026-11-27 --source-url https://dune.com/queries/9201728 \
  --snapshot-sha256 <sha256> --basis added_date --output data/raw/exchange_labels/exchange_labels.csv

# 2) 冻结前定向流出 → data/observations/expansion/exchange_outflows.{csv,summary.json}
python3 scripts/import_dune_exchange_outflows.py \
  --ofac-csv ../dune/ofac_exchange_outflow.csv \
  --ofac-summary ../dune/ofac_exchange_outflow_summary.json \
  --ofac-meta ../dune/ofac_exchange_outflow.meta.json \
  --cluster-csv ../dune/20261029_cluster_exchange_outflow.csv \
  --cluster-summary ../dune/20261029_cluster_exchange_outflow_summary.json \
  --cluster-execution 01M8E8P9Q0DZPSCZ0NN3PP4FZV

# 3) Base/Arbitrum 事件与截止余额（已有）
python3 scripts/import_dune_evm_blacklist.py ...
python3 scripts/collect_evm_cutoff_balances.py --chain base --workers 8
python3 scripts/collect_evm_cutoff_balances.py --chain arbitrum --workers 8

# 4) 组装并落盘扩展层快照（可选，看板默认内存重算）
python3 scripts/expansion_overview.py --write --summary
```

看板请求时直接读取本地文件并在进程内重算（按文件 mtime 缓存），因此刷新页面即反映新的 `data/` 内容；`--write` 只是为离线复现与人工核对留一份固定快照 + manifest。

### 2.1 TRON 同窗重取（TronGrid）

```bash
set -a; source .env; set +a      # 需要 TRONGRID_API_KEY
python3 scripts/backfill_tron_usdt.py --start 2024-01-01T00:00:00Z --end 2026-10-01T00:00:00Z \
  --window-days 30 --receipt-samples 16 --output data/observations/tron-aligned
```

重取结果 9,013 条（加黑 8,064 / 移除 949）与 `docs/aligned-study.md` 的 TRON 计数逐项一致，回执抽样 16/16 `match`；文档基准放在 `config/aligned_study_reference.json`（记出处，仅作对照）。详见 [TRON 同窗重取与文档基准核对](tron-grid-verification.md)。

### 2.2 第二来源复核

```bash
set -a; source .env; set +a
python3 scripts/backfill_evm_usdc.py --chain arbitrum --logs-source etherscan \
  --etherscan-chunk-blocks 20000000 --rpc "$ARBITRUM_RPC_URL" \
  --output data/observations/expansion/second_source/arbitrum-etherscan
python3 scripts/verify_evm_second_source.py --chains arbitrum,base
```

Arbitrum 用 Etherscan V2 全量重取后逐条对照（521/521 一致）；Base 因免费 RPC 的 `eth_getLogs` 区间限制（Alchemy/BlastAPI 10 区块、drpc 100、Tenderly 无 key 1000）改为分层抽样，本次 66/66 命中。详见 [单一来源复核](second-source-verification.md)。

## 3. 口径要点

- **事件**：Dune `tokens.logs` 解码的 Base / Arbitrum USDC `Blacklisted` / `UnBlacklisted`，窗口 2024-01-01 → 2026-10-01；`freezing` 对应加黑日志，`unfreezing` 对应移除日志。USDC 无 `destruction` 事件，销毁不在本层。
- **截止余额**：2026-10-01T00:00:00Z 之前最后一个区块（Base 52,011,726 / Arbitrum 510,496,863），只对事件序列重建后仍处 `blacklisted` 的地址调用 `balanceOf`。这是 **D2 类口径**（截止时余额），不是冻结瞬间 D1，不能与 Ethereum D1 相加。
- **标签重叠**：仅当 `label_date` 严格早于事件 UTC 日期才计入；标签为日粒度，同日不可判定。Ethereum 的日志清单本身不带时间，区块时间依次从同窗 `events.csv`（按 tx+log_index）与 `data/observations/expansion/ethereum_log_times.json`（仅与标签重合的 4 个区块，经归档 RPC 取得）补齐；两者都缺时该行不参与重叠计算。统计只计入加黑事件：Ethereum 3 起 / 2 个地址，把移除计入为 4 起（与 `docs/exchange-outflow.md` 的 4 事件口径一致）。
- **定向流出**：只统计 `from = 冻结地址` 的直接转出且对手方已被标签为交易所充值/热钱包地址；不含经中间地址或合约的间接路径。`block_time` 只到秒，无法区分同一秒内转账与冻结的先后。
- **集群剔除口径**：2026-10-29 集群中 `0x28c6…1d60`（Binance 热钱包）自身被冻结两次（USDT/USDC），其冻结前转出属交易所运营/归集流量，单独剔除后报告；其余 11 个事件的 1 天标签占比 2.60%、7 天 7.63%。

## 4. 降级与完整性

- 任一文件缺失：对应区块返回 `null`（或该链留空），并在 `warnings` 中给出可读原因；看板顶部显示「离线降级提示」，不插值、不补造。
- 摘要校验：`events.csv`、`cutoff_balances.csv`、`exchange_labels.csv`、`exchange_outflows.summary.json` 的实际 SHA-256 与各自摘要中的声明值比对，不一致时 `integrity.*_match = false` 并在看板标红。
- 导入器（`import_dune_exchange_outflows.py`）会从逐事件行重算总额，并要求与 Dune 导出摘要**逐位一致**；不一致直接报错终止，避免看板展示与记录 execution id 脱节的数字。`<nil>` 表示窗口内无匹配转账，按 0 处理并在输出中记录该规则。

## 5. 解释边界

- 交易所热钱包转出可能包含内部归集、提现运营动作，不能等同"用户把资金转进交易所"。
- 2026-10-29 集群的公开触发原因未知；相关结论只做描述，不推断规避行为或执法有效性。
- Base / Arbitrum 事件来自单次 Dune 导出，未做第二轮独立端点复核；与 Ethereum 归档基线（双源最终性核验）的可信度不同。
- 标签只覆盖 CEX 热/冷钱包与充值地址，不含 DEX、跨链桥、OTC 柜台等其他出口。

## 6. 验证

```bash
python3 -m unittest discover -s tests    # 含扩展层与流出导入的离线测试
python3 scripts/expansion_overview.py --summary
```

测试覆盖：月度序列补零、截止余额合计与逐地址行一致性、标签同日不匹配、缺失文件降级、摘要不一致告警、导入器对 Dune 摘要的强制校验。

## 分析层时间戳约定（2026-11-28）

每个分析块带三个时间字段，含义不同：

- `generated_at_utc`：该分析**首次生成**的时间（报告口径的溯源），刷新不覆盖；
- `refreshed_at_utc`：最近一次**复现运行**时间（`verify_analysis.py` 写入，不改变数据）；
- `data_as_of_utc`：输入数据**实际覆盖到**的最后事件时间（如制裁匹配 2026-09-30、图聚类 2026-10-29）。

看板在这四块（制裁匹配、TronScan 覆盖、转账图聚类、窗口敏感性）的脚注里显示「数据截至 … · 重算于 …」；
`sanctions_multi_list` 另带 `data_as_of_by_chain`（Ethereum 11-13 / Base、Arbitrum、TRON 09-30）。
