# TRON USDT 同窗重取与文档基准核对（TronGrid）

日期：2026-11-27
脚本：`scripts/backfill_tron_usdt.py`
数据：`data/observations/tron-aligned/`（gitignored）
结论：**同窗窗口重取 9,013 条日志（加黑 8,064 / 移除 949），与交付版文档基准逐项一致；16 条回执抽样全部 `match`。**

## 1. 目的与边界

交付版的同窗数据集（33 个月）里，TRON USDT 的加黑/移除事件沿用固定采集快照，来源是 TronGrid；论文与 `docs/aligned-study.md` 报的是 **加黑 8,064 / 移除 949**。本文件回答两个问题：

1. 在有 TronGrid API key 的条件下，从原服务重新拉取同一窗口，能否**逐笔复现**这两个数字？
2. 抽样交易回执后，事件的位置（区块、日志索引、地址、主题）是否与日志一致？

**边界**：这是**同源重取**（同一家 TronGrid），验证的是可复现性与回执一致性，**不是**独立于 TronGrid 的第二来源；也不能解决 TRON 历史区块余额不可得的问题（见 §5）。

## 2. 方法

```bash
cd BlackList
set -a; source .env; set +a      # 需要 TRONGRID_API_KEY
python3 scripts/backfill_tron_usdt.py \
  --start 2024-01-01T00:00:00Z \
  --end   2026-10-01T00:00:00Z \
  --window-days 30 \
  --receipt-samples 16 \
  --output data/observations/tron-aligned
```

- 合约：`TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t`（TRON USDT）；事件：`AddedBlackList` / `RemovedBlackList`。
- 分页：按 30 天窗口调用 `GET /v1/contracts/{contract}/events`，`only_confirmed=true`、`order_by=block_timestamp,asc`、`limit=200`，用 `meta.fingerprint` 翻页；共 34 个窗口。
- 去重主键：`(transaction_id, event_index)`；与同窗数据集的主键 `chain + transaction_hash + log_index` 一致。
- 断点：SQLite 事务推进 `next`，重复运行会接着已有断点；窗口固定，换窗口必须换输出目录。
- 回执核验：对均匀分布的 16 条事件（加黑/移除各 8）调用 `/walletsolidity/gettransactioninfobyid`，核对交易 ID、区块号、日志索引、合约地址、事件主题与目标地址。

## 3. 结果

| 指标 | 本次重取 | 文档基准（`docs/aligned-study.md`） | 差异 |
| --- | ---: | ---: | ---: |
| 加黑日志 | **8,064** | 8,064 | 0 |
| 移除日志 | **949** | 949 | 0 |
| 合计事件 | **9,013** | 9,013 | 0 |
| 窗口覆盖 | 2024-01-01 → 2026-10-01（完整 33 月） | 同左 | — |
| 区块范围 | 57,833,074 → 86,704,100 | 期末块 86,713,408 | 末条事件早于期末块 |
| 回执抽样 | **16 / 16 `match`** | 5 条销毁回执（原数据集） | 本次覆盖加黑/移除 |

- 最早一条：2024-01-01T18:14:24Z（区块 57,833,074，加黑）；最晚一条：2026-09-30T16:14:24Z（区块 86,704,100，加黑）。
- 按月聚合后 33 个月均有数据；加黑峰值在 2025-07（1,069 条），其次 2026-03（754）、2026-09（535）。
- 事件表 `data/observations/tron-aligned/events.csv` 的 SHA-256 记录在看板 `/api/overview.expansion.tron_crosscheck.source.sha256`，本次为 `b8fcb432…5e2e`。

## 4. 与既有结论的关系

- 这组数字**不新增**研究结论，只是把「同窗数据集里的 TRON 计数」从"沿用固定快照"升级为"可在本机用当前 TronGrid 逐笔重放并核对回执"。
- 它降低了 `pj/feedback-status.md` 风险清单里"同窗数据 provenance 需写明"的程度：至少 TRON 加黑/移除计数与回执是可复核的；Ethereum 侧仍依赖双归档 RPC 的核验记录。
- 数据源未来变化仍可能改变结果；本文件绑定上面的窗口、脚本参数与输出 SHA-256，不绑定服务端未来版本。

## 5. 仍未解决

1. **TRON 任意历史区块余额**：公开 `eth_call` / `getaccount` 只执行最新状态，无法在期末块（86,713,408）查询 `balanceOf`，因此 7,697 个期末仍被加黑地址的余额依旧记为缺失（known-issues G-04/G-09）。本次只解决事件与回执，不解决余额。
2. **单源**：TronGrid 之外没有第二家 TRON 索引做过逐笔对照；TronScan/usdt.lawyer 只用于金额索引与 tracker 覆盖对照。
3. **销毁事件**未纳入本次重取（原数据集单独按月重采 `DestroyedBlackFunds`）；如需完整复核应追加该事件类型。

## 6. 看板呈现

「链上扩展」页新增 **TRON USDT 同窗重取复核（TronGrid）** 面板：事件数、回执抽样、与文档基准的逐项对照、窗口覆盖、区块范围、事件表 SHA-256 与月度加黑柱图；文档基准取自 `config/aligned_study_reference.json`（记录出处 `docs/aligned-study.md`，仅作对照，不替代重建）。缺失 `data/observations/tron-aligned/` 时该块降级为 `null` 并写入 `warnings`。

下载端点：`/tron-aligned-events.csv`、`/tron-receipt-sample.csv`、`/tron-aligned-summary.json`。
