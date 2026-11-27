# 单一来源复核：Base / Arbitrum USDC 事件的第二提供方对照

日期：2026-11-27
脚本：`scripts/backfill_evm_usdc.py`（第二来源采集）+ `scripts/verify_evm_second_source.py`（对照）
数据：`data/observations/expansion/second_source/`（gitignored）
结论：**Arbitrum 全量 521 条逐条一致（缺失 0、差异 0）；Base 分层抽样 66 条全部命中一致。** 这把 known-issues G-08 的"单源 Dune"从结构性缺口降为"Arbitrum 已双源、Base 抽样复核"。

## 1. 为什么要做

扩展层的 Base / Arbitrum 事件最初只来自一次 Dune 导出（execution `01M8E8GG30M310Z1X34FWE332H`）。单一来源无法排除导出、解码或时间窗口的偶然错误，所以用**独立提供方**重新取一遍并逐条比对：

- **Arbitrum**：Etherscan API V2（免费版覆盖 chainid 42161），全量重取；
- **Base**：免费 RPC 的 `eth_getLogs` 区间上限太严（见 §3），无法全量重扫，改用**分层抽样**（每个 UTC 月最多 3 条、按区块号等距），每条在 Tenderly 公共 Base 网关的 1000 区块窗口内核对。

## 2. 方法

```bash
cd BlackList_最终交付版
set -a; source .env; set +a

# 1) Arbitrum 全量重取（Etherscan V2，免费额度内）
python3 scripts/backfill_evm_usdc.py --chain arbitrum --logs-source etherscan \
  --etherscan-chunk-blocks 20000000 --rpc "$ARBITRUM_RPC_URL" \
  --output data/observations/expansion/second_source/arbitrum-etherscan

# 2) 全量对照 + Base 分层抽样复核
python3 scripts/verify_evm_second_source.py --chains arbitrum,base --per-month 3 --sample-limit 120
```

- 主键：`(transaction_hash, log_index)`；对照字段：`address`、`event_type`、`block_number`、`block_time_utc`。
- Base 抽样：先按 UTC 月分组，每月按区块号等距取至多 3 条；每条记录第二来源窗口内返回的日志数，未命中即记为 `missing_in_second`。
- 采集端校验：只接受目标合约 + 两个已知 topic0；拒绝 removed 日志；Etherscan 偶发返回空 `logIndex`（`"0x"`）时，用 `eth_getTransactionReceipt` 回执还原索引（本次 Window 内出现 1 条）。

## 3. 免费 RPC 的区间限制（实测，2026-11-27）

| 提供方 | `eth_getLogs` 允许区间 | 结果 |
| --- | --- | --- |
| Alchemy（`BASE_RPC_URL` / `ARBITRUM_RPC_URL`） | **10 个区块** | 无法用于全量历史扫描 |
| BlastAPI 公共端点 | 10 个区块 | 同左 |
| drpc（`base.drpc.org`） | 100 个区块 | 同左 |
| Tenderly 公共网关（无 key） | **1000 个区块** | 用于 Base 抽样（每样本只需 ±5 区块） |
| publicnode | 需个人 token 才能查归档日志 | 403 |
| Blockscout（`base.blockscout.com`） | Cloudflare 拦截 | 403 |
| Routescan | `chain not supported` | 不可用 |
| Etherscan V2（Base 8453） | **付费版才覆盖** | 免费版拒绝 |

所以"Base 全量双源"需要 Etherscan Lite 付费版或自建归档节点；当前方案用抽样把可见性从 0 提到 66 条。

## 4. 结果

| 链 | 主来源 | 第二来源 | 方式 | 匹配 | 缺失 | 字段差异 | 结论 |
| --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Arbitrum | 521（428 冻 / 93 解） | Etherscan API V2 | 全量逐条 | **521** | 0 | 0 | 完全一致 |
| Base | 529（437 / 92） | Tenderly 公共网关 | 分层抽样 | **66 / 66** | 0 | 0 | 抽样一致 |

- Arbitrum 第二来源的事件数、加黑/解冻构成、唯一地址数（517）与主来源完全相同；`block_number`、`block_time_utc`、`address`、`event_type` 逐字段相等。
- Base 抽样覆盖 32 个月中的每年、每月均有样本（每月 ≤3 条，共 66 条 = 529 的 12.5%），未发现缺失或字段差异。
- 摘要与 SHA-256：
  - Arbitrum 主来源 `data/observations/arbitrum/events.csv` → `dbf81d95…`
  - Arbitrum 第二来源 `…/second_source/arbitrum-etherscan/events.csv` → `d80e5dc4…`
  - 对照结果 `…/second_source/comparison.json` → `04396976…`

## 5. 解释边界

1. **Arbitrum 是双源，不是双"独立索引"**：Etherscan 与 Dune 都自建索引，但两者的解码与入库管线不同，足以排除单次导出的偶发错误；仍不等于链上共识层的独立验证（后者需自建节点重放）。
2. **Base 是抽样，不是全量**：66 条全部一致能支持"未发现系统性差异"，不能支持"529 条逐条已核验"。报告措辞必须写"分层抽样 66 条"。
3. 第二来源只覆盖 `Blacklisted` / `UnBlacklisted` 两类事件；USDC 的销毁事件不在本次复核范围（该链无销毁事件）。
4. 免费额度会变化：Etherscan 免费版 3 请求/秒、10 万/日；Tenderly 无 key 1000 区块/次。重跑前先确认当前额度。

## 6. 看板呈现

「链上扩展」页新增 **单一来源复核：第二提供方对照** 面板：链路、方式（全量/抽样）、提供方、主来源事件数、复核量、匹配数、缺失/差异数与结论标签；差异明细可从 `/second-source-differences.csv` 下载，完整结构见 `/second-source-comparison.json`。
