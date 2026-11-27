# Dune 试用计划：交易所标签导出（W2 准备）

日期：2026-11-27
目的：在不长期付费的前提下，一次性导出**带日期的 CEX 地址标签**，用于"冻结前资金是否流向交易所"的分析。Dune 免费版自 2026-09 起为 view-only（不能跑查询/导出），新账号有 7 天试用；因此按"每人一个试用账号、分工导出不同切片"执行。

## 1. 账号与时间安排

| 账号 | 负责人 | 第几天 | 导出内容 |
| --- | --- | --- | --- |
| A | 成员 1 | 1–2 | Ethereum：`cex.addresses` + `cex.deposit_addresses` |
| B | 成员 2 | 3–4 | Base + Arbitrum：CEX 地址与充值地址（若 W3 扩链确定） |
| C | 成员 3 | 5–6 | 验证样本、重复导出、Tron（可选）或补充标签 |

规则：

- 每人用**自己的邮箱/身份**注册，不共享账号密码；
- 试用通常需要绑定支付方式并可能预授权，**第 7 天前取消**，避免自动续费；
- 每个账号 2,500 credits；先跑小查询（`LIMIT`）确认 gated 状态，再全量导出；
- 若 CEX 数据集 gated（需要 entitlement），试用也可能查不了——立即记录并走 fallback。

## 2. 第一步：确认数据集可查（gated check）

Dune SQL 试跑（用最小 `LIMIT` 省 credits）：

```sql
-- Q0：gated 检查
SELECT * FROM cex.addresses LIMIT 1;

-- Q0b：字段名检查（不同时期字段可能变化）
SELECT * FROM cex.addresses LIMIT 1;
SELECT * FROM cex.deposit_addresses LIMIT 1;
```

如果报 entitlement/gated：记录错误信息，改走第 5 节 fallback，不要继续烧 credits。

## 3. 导出查询（按切片）

> 表名与字段以 Dune 当前 data catalog 为准；以下按项目 b-layer-options 已调研的字段写，执行前先用 `LIMIT 1` 核对字段名。

### Q1：交易所自身地址（热/冷钱包）

```sql
SELECT
  blockchain,
  address,
  cex_name,
  added_date
FROM cex.addresses
WHERE blockchain IN ('ethereum', 'base', 'arbitrum')
ORDER BY blockchain, cex_name, added_date;
```

### Q2：交易所用户充值地址（关键）

```sql
SELECT
  blockchain,
  address,
  cex_name,
  deposit_first_block_time,
  consolidation_first_block_time
FROM cex.deposit_addresses
WHERE blockchain IN ('ethereum', 'base', 'arbitrum')
ORDER BY blockchain, cex_name;
```

### Q3（可选）：通用 CEX 标签

```sql
SELECT blockchain, address, name, category, label_type, created_at
FROM labels.addresses
WHERE blockchain IN ('ethereum', 'base', 'arbitrum')
  AND label_type = 'cex';
```

导出注意：

- 先用 `COUNT(*)` 估算行数与 credits；
- 导出 CSV/JSON，记录查询 SQL、导出时间、行数、文件 sha256；
- 许可：Dune 标签通常只允许内部使用，论文只报聚合、不发布逐地址标签。

## 4. 导出后的落库与转换

1. 原始导出存 `data/raw/exchange_labels/<source>/<date>/`（不入 git），写 `manifest.json`（URL/SQL/时间/sha256/行数）；
2. 转换为统一格式 `config/exchange_labels.csv`：

```text
chain,address,entity,label_date,label_date_basis,wallet_type,source_name,source_url,snapshot_sha256
```

- `label_date` 取 `added_date` 或 `consolidation_first_block_time` 的日期（日粒度）；
- 无日期标签保留但标空，按 R5 只做 missing-label 敏感性；
- 同一地址多来源标签保留全部，分析时取最早日期并报告冲突；
- 只允许 `label_date < event_date` 的标签参与主分析。

## 5. Fallback（Dune 不可用时）

| 方案 | 说明 |
| --- | --- |
| Bitquery Address Labels | 38 链、含 Tron；付费数据集，需账号/预算 |
| 交易所 PoR 公开地址表 | 只覆盖热/冷钱包，有发布日；覆盖低但免费 |
| 公开标签快照 | DataDr69 2023-06-07、eth-labels 等；多数无逐条日期，只能做敏感性 |
| 学校/教育账号 | 询问课程老师是否有 Dune 教育/研究 credits |
| 团队合买 1 个月 Analyst | 约 $65/月；导出后取消，人均成本低、合规 |

## 6. 与 W2 分析的衔接

- 标签导出完成后，先运行 `scripts/import_exchange_labels.py`（待实现）做格式/日期校验；
- 再运行转账采集（`scripts/collect_transfer_windows.py`，待实现）获取冻结地址的转出对手方；
- 最后运行 `scripts/analyze_exchange_outflows.py`（待实现）计算"流向标签交易所"的份额、覆盖率与置信区间；
- 覆盖率低于阈值时输出 `not_reportable` + 覆盖数字，不写 0。

## 7. 合规提醒

- 遵守 Dune 服务条款与数据许可；不共享账号、不转售标签；
- 论文/报告只发布聚合统计与来源说明；
- 导出快照保留，保证结果可复核；Dune 数据更新后旧快照仍可离线重算。
