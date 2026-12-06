# 已登记缺口（2026-11-18）

本文件只记录当前仍存在的缺口、取值与影响面，数据口径以主表为准。

- 审计：`python scripts/audit_dataset.py` → 67 项，67 通过、0 失败（`data/derived/dataset_audit.json`；
  分组说明见 `docs/dataset-audit.md`）
- 核心集：`data/recon/core_64c8c7f9452291663926113a2b1ecc20/`（`data_digest = 49db21c8…2fd5`）

## 1. 与缺口相关的口径

- D2 总体 3,573 行 = USDT 2,867 + USDC 706。其中 29 个 USDT 地址在观察期前首次冻结、观察期内
  无事件、截止日仍未解冻，只写入 `balances`（`reference_event_id` 为空，`notes` 记录首次冻结区块），
  不写入 `events`，也不参与事件计数或 issuer 事件比较；合计 62,418.456433 USDT，D2 USDT 合计
  2,352,542,587.677342。因此 D2 地址数（2,867）与 USDT 事件涉及地址数不能相减对齐。
- `blacklist_transition = false` 共 1,352 条：1,260 条 `destruction`（销毁不改变黑名单状态位，
  `before = after = blacklisted`）与 92 条按 R9 不产生 D1 的 `freezing` / `unfreezing`。
  按 `blacklist_transition` 过滤事件时，这 1,352 条都不进入。

## 2. 缺口清单（G-01、G-02 已关闭，其余五项仍在）

G-01 已于 2026-11-17 关闭；G-02 已于 2026-11-18 关闭。保留行号以便引用。

| ID | 缺口 | 当前取值 | 影响 | 登记位置 |
| --- | --- | --- | --- | --- |
| G-01 | 人工签署（**2026-11-17 已关闭**） | 26 行分层抽样由 `pbn` 签署，26/26 `match`；`check_signoff.py --validate` 退出码 0；全量验证表 `reviewer` 仍为 `agent:auto-cross-check`（设计如此） | 抽样签署覆盖 26 行，不等于 21,492 行逐行签字；该差异已在验证表与正文声明 | `docs/manual-signoff.md` §4、`docs/validation-table.md` §8 |
| G-02 | 制裁指定日期（**2026-11-18 已关闭**） | 官方 SDN Advanced XML 的实体级 `EntryEvent` 日期已接入：193/193 个匹配事件、94/94 个地址有日期，`designation_date` / `day`；与 2026-10-09 第三方解析表在 91 个重叠地址上零差异 | 日期是实体级，不是地址级上榜日；>365 天与负值在受限分析里单列，不进入中位数 | `config/ofac_advanced.json`、`docs/matching-and-missingness.md` |
| G-03 | 交易所标签层（**v3 已部分补齐**） | 9,680 条带日期 CEX 标签（Ethereum 4,392 / Base 3,250 / Arbitrum 2,038），`label_date < event_date` 前视保护 | 「直接转出到标签交易所地址」的金额可报告；**交易所用户身份、完整充值地址清单仍不可得**，不等于全部资金出口（DEX/桥/OTC 不在内） | `docs/exchange-outflow.md`、本文件 §3 |
| G-04 | 215 条 USDC 事件的中间实现未登记指纹 | `contract_version_confidence = low` | 不进入版本敏感比较 | `docs/core-event-set.md` |
| G-05 | 原归档基线链范围只做 Ethereum（**跨链事件已在同窗研究版补齐**） | 原归档批次中 Tron 为 `registered_pending`；新版同窗研究已补齐 TRON USDT 加黑/移除/销毁事件，仅 TRON 历史任意区块归档余额受公开节点限制仍不可用 | 原归档基线内不做跨链表述；跨链统计须按同窗研究版（`docs/aligned-study.md`）口径说明 | `docs/supporting-materials.md` §4、`docs/aligned-study.md` |
| G-06 | 观察期前 90 条 USDT 事件不入核心集 | 逐条在 `scope_excluded.csv` | 事件计数与 issuer 比较不含它们；其中仍冻结地址的 **D2 余额**已计入 `balances` 的 `at_study_cutoff` 行 | `docs/study-scope.md` §3 |
| G-07 | 多事件交易结构性为 0 | 0 / 6,060 笔 | 以多日志交易与跨交易序列替代验证 | `docs/study-scope.md` §2 |

## 3. 扩展层（2026-11-27 新增）

- **G-03 的结论只适用于原 Ethereum 归档基线。** 扩展层已接入 Dune 带日期的 CEX 标签（9,680 条，Ethereum 4,392 / Base 3,250 / Arbitrum 2,038）并对 `label_date` 做前视保护；但它只覆盖交易所热/冷钱包与充值地址，回答的是「直接转出到标签地址的金额」，不等于全部资金出口（DEX、跨链桥、OTC 不在内）。
- **G-08 扩展层来源已部分补齐（2026-11-27 更新）。** Arbitrum 事件经 Etherscan API V2 全量重取后与 Dune 导入**逐条一致（521/521，缺失 0、字段差异 0）**；Base 因免费 RPC 的 `eth_getLogs` 区间限制（10–1000 区块）改用**分层抽样 66/66 一致**，仍非全量。2026-10-01 截止余额仍为 Alchemy 归档单源 `eth_call`（434/434、424/424 成功）。详见 `docs/second-source-verification.md`。
- **G-09 口径不可混用。** 截止余额是 **D2 类**（2026-10-01T00:00:00Z 时仍被冻结），不能与 Ethereum 冻结瞬间 D1 相加或直接比较；观察期开始前已冻结且窗口内无事件的地址不在表内。
- **G-10 流出窗口只到秒。** `block_time` 只到秒，无法区分同一秒内转账与冻结的先后；交易所热钱包转出可能含内部归集，不解释为用户行为。

- **G-11 TRON 事件已可复现，但余额仍不可得。** 用配置好的 TronGrid key 重取同窗窗口得到 9,013 条日志（加黑 8,064 / 移除 949），与 `docs/aligned-study.md` 逐项一致，16 条回执抽样全部 `match`（`docs/tron-grid-verification.md`）。这解决事件计数与回执的可复现性，**不解决** G-04/G-09：TRON 公开节点只执行最新合约状态，期末块余额依旧记为缺失。

## 4. 验证

```bash
python scripts/audit_dataset.py --write     # 67/67 通过
python scripts/reconstruct_core.py --check  # 摘要、列集合、链登记、排除与覆盖算术
python scripts/reconstruct_matches.py --check
python scripts/reconstruct_comparison.py --check
python scripts/reconstruct_restricted.py --check
python scripts/reconstruct_materials.py --check
```

每个入口的 `--check` 都不联网、不写盘，只按当前主表重算摘要与计数并逐行比对。
