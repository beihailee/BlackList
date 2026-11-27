# TronScan 覆盖对照：固定快照与双向差异分解（C5）

日期：2026-11-27
脚本：`scripts/collect_tracker_snapshots.py --source tronscan_blacklist`（抓取）+ `scripts/compare_tracker_coverage.py`（对照）
数据：`data/observations/trackers/tronscan_blacklist_20261127T124309Z.json`（gitignored）、`data/observations/expansion/tracker_coverage.json`
结论：**我们的 TronGrid 事件表是 TronScan 快照的超集**——同一窗口内追踪器 7,128 行全部能在我们表里找到，我们另有 936 条加黑事件未被追踪器收录（覆盖率 88.39%），缺口集中在 2026 年（80.21%）。

## 1. 目的

C5 要求把我们的计数与主流公开 tracker 对账。此前两个遗留问题：① 只比过一个时间点的数字；② 只报了"追踪器比我们少 X%"，没有分解方向。本轮用**固定快照 + 双向 join** 回答两个问题：

1. 我们的加黑事件有多少被 TronScan 收录？（覆盖率）
2. 追踪器在同一窗口内有多少行是**我们表里没有**的？（反方向残差）

## 2. 方法

```bash
cd BlackList_最终交付版
set -a; source .env; set +a     # 需要 TRONSCAN_API_KEY

python3 scripts/collect_tracker_snapshots.py --source tronscan_blacklist
python3 scripts/compare_tracker_coverage.py
```

- 端点：`GET https://apilist.tronscanapi.com/api/stableCoin/blackList?direction=1&limit=100&sort=2&start=N`，分页直到取满 `total`；原始 payload、抓取时间、URL、SHA-256 写入 `data/observations/trackers/manifest.json`。
- 本次快照：**8,365 行**（USDT 8,364 + TUSD 1），时间跨度 2020-06-26 → 2026-11-26，sha256 `b8da6348…5a0d`。
- 对照口径：按**交易哈希** join（TronScan 不返回与链上地址一一对应的字段），窗口固定为我们同窗数据集 [2024-01-01, 2026-10-01)；我们的事件表来自 TronGrid 重取（`data/observations/tron-aligned/`，8,064 加黑 / 949 移除）。

## 3. 结果

| 方向 | 数值 |
| --- | ---: |
| 我们窗口内加黑 / 移除 | 8,064 / 949 |
| 追踪器快照（全时段） | 8,365 |
| 追踪器窗口内行数 | 7,128 |
| **被追踪器收录（我们 → 追踪器）** | **7,128（88.39%）** |
| **未被收录（我们独有）** | **936** |
| **追踪器窗口内我们表里没有的行** | **0** |
| 重复交易哈希 | 0 |

按年拆解（覆盖率下滑是关键信号）：

| 年份 | 我们加黑 | 被收录 | 覆盖率 |
| --- | ---: | ---: | ---: |
| 2024 | 1,225 | 1,140 | 93.06% |
| 2025 | 3,509 | 3,317 | 94.53% |
| 2026（至 09-30） | 3,330 | 2,671 | **80.21%** |

- 交叉验证：本次 7,128 / 8,064 = **-11.61%**，与交付版文档里"TronScan 7,129 vs 8,064（-11.59%）"几乎完全一致；快照从 8,271 长到 8,365 并没有改变窗口内覆盖，说明新增行落在窗口外或我们已覆盖的事件上。
- 反方向为 0 说明：在这套口径下，TronScan 没有"我们没有"的加黑事件——它是我们表的子集，不适合作为分母或全量基准。
- 移除事件 0 命中：该快照只列加黑，不含解冻，所以解冻数无法用它核对（仍需 TronGrid 自己）。

## 4. 解释边界

1. **只按交易哈希 join**：同一交易里若有多条黑名单日志，会被折叠；TronScan 的 `blackAddress` 字段与我们链上地址的对应关系不稳定（部分行填的是合约地址），因此没有做地址/金额二次校验。
2. 追踪器口径随快照变化；本文件的所有数字只绑定上面那次抓取（sha256 固定）。要看漂移需连续多日抓取后比较。
3. 未收录的 936 条不等于"错误"：可能是追踪器未索引、过滤或延迟；报告里只能写"追踪器未收录"，不能写"追踪器错"。
4. 2026 年覆盖率明显更低（80.21%），与"最近事件尚未被索引"的解释一致，但不能据此推断索引延迟的具体机制。

## 5. 看板呈现

「链上扩展」页新增 **TronScan 覆盖对照（固定快照）** 面板：覆盖率标签、快照行数/时间、双向匹配数、按年表格、快照 SHA-256；差异明细（936 条我们独有 + 反方向残差）可下载 `/tracker-coverage-evidence.csv`，完整结构见 `/tracker-coverage.json`。
