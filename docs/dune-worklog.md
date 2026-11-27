# Dune MCP 与交易所/多链数据工作记录

日期：2026-11-27
分支：`feat/expansion`

## 1. 接入方式

- Dune 官方远程 MCP：`https://api.dune.com/mcp/v1`（Streamable HTTP）
- DSH 配置型 bundle：`pj/dsh-plugins/mcp-dune/`（`serverName=dune`，`X-DUNE-API-KEY=${credential:DUNE_API_KEY}`）
- 工具：`mcp__dune__searchTables`、`mcp__dune__createAndExecuteQuery`、`mcp__dune__getExecutionResults` 等
- API key 存在 `~/.dsh/.credentials.yaml` 的 `refs.DUNE_API_KEY`，不写入仓库

## 2. 已执行查询

| Query ID | 用途 | 结果 | Execution ID |
| --- | --- | --- | --- |
| 9201718 | gated 检查：`cex.addresses` 按链计数 | Ethereum 4,392；Base 3,250；Arbitrum 2,038 | `01M8E8CC578HC24M93PHVCMGAT` |
| 9201720 | `cex.addresses` 字段检查 | 字段：blockchain, address, cex_name, distinct_name, added_by, added_date | `01M8E8CM9WTGQS1693ZFDVZDAA` |
| 9201721 | `cex.deposit_addresses` 计数 | Ethereum 52,710,339；Base 2,167,966；Arbitrum 6,408,669（**暂不全量导出**） | `01M8E8CRPVCDAB8CR46TW65VSH` |
| 9201728 | 导出 CEX 标签（Eth/Base/Arb） | 9,680 行（全部有 `added_date`） | `01M8E8DJB67Z7MTFA81RE0K1CW` |
| 9201736 | Base/Arbitrum USDC 黑名单日志计数 | Base 529；Arbitrum 521（33 个月） | `01M8E8F73K44QWY5C28H6C0MTY` |
| 9201743 | 导出 Base/Arbitrum USDC 黑名单日志 | 1,050 行（Base 529 / Arbitrum 521） | `01M8E8GG30M310Z1X34FWE332H` |

导出快照：

- `pj/dune/cex_addresses.csv`，sha256 `1242f2d945ff4870413cf3982c6126147de38e054857a9c105ae410a0596c2d1`（884,561 bytes）
- `pj/dune/base_arbitrum_usdc_blacklist_events.csv`，sha256 `a58a4441fe56bbb15f31adb1f7125f9a3187fddc1225e41b2d059f1494c14b6d`（381,410 bytes）

## 3. 导入结果

### 交易所标签

`scripts/import_exchange_labels.py` → `data/raw/exchange_labels/exchange_labels.csv`

- 9,680 行标签，全部带日期（`added_date`）；唯一地址约 4,729 个
- 按链：Ethereum 4,392 / Base 3,250 / Arbitrum 2,038
- `config/exchange_labels.summary.json` 为汇总；原始 CSV 留在 `data/raw/`（gitignored）

### Base / Arbitrum 事件

`scripts/import_dune_evm_blacklist.py` → `data/observations/{base,arbitrum}/`

| 链 | 日志数 | freezing | unfreezing | 唯一地址 | 时间范围 |
| --- | ---: | ---: | ---: | ---: | --- |
| Base | 529 | 437 | 92 | 526 | 2024-02-06 21:11:25Z – 2026-09-30 14:44:29Z |
| Arbitrum | 521 | 428 | 93 | 517 | 2024-02-06 21:13:59Z – 2026-09-30 14:42:56Z |

## 4. 标签重叠（初步）

用"标签日期早于事件日期"做前视保护后：

- Ethereum 5,970 条事件中 **4 条**命中 CEX 热钱包标签（2 个唯一地址）：
  - `0x8badd8b5…`（Blockchain.com，2026-03-23 冻结 / 2026-05-12 解冻）
  - `0x28c6c062…`（Binance，2026-10-29 两次冻结）
- Base / Arbitrum 事件：**0 条**命中（标签只覆盖热/冷钱包，不含用户充值地址）
- BlockSec USDC tracker 最近 100 条中 **2 条**命中（Ethereum/Base 的 Binance 热钱包）

**解释**：`cex.addresses` 是交易所自身钱包，不是用户充值地址；"冻结前资金是否流向交易所"必须用 `cex.deposit_addresses`（或等价标签）与转账对手方联结，不能把热钱包标签当成全部。

## 5. 下一步

1. **交易所定向流出**：用 Dune `tokens_ethereum.transfers`（或对应链 transfers 表）与 `cex.deposit_addresses` 直接 join，先做 OFAC 子集（94 地址）；
2. Base/Arbitrum 余额：无归档 provider 时标缺失；Dune balances 数据集可能 gated，需确认；
3. 把 Base/Arbitrum 事件并入看板/同窗数据集（先事件表，不含余额）；
4. 更新 `docs/expansion-spike.md` 与 `feedback-status.md`。

## 6. 交易所定向流出结果（2026-11-27）

已用 Dune `tokens.transfers` + `cex.deposit_addresses`/`cex.addresses` 首次算出"冻结前直接流向标签交易所"的份额：

- OFAC 189 个起点：1 天总流出 0，7 天仅 103.966679 USDT，流向标签交易所为 0；
- 2026-10-29 集群 13 个起点：1 天总流出 5.901B、标签 1.013B（17.16%）；7 天 12.419B、标签 4.058B（32.67%）；剔除 Binance 热钱包后为 2.60% / 7.63%。

详见 [exchange-outflow.md](exchange-outflow.md)。SQL 在 `docs/dune-sql/`，原始 CSV 在 `pj/dune/`（不提交）。

## 7. 看板接入（2026-11-27）

扩展层已并入本地看板，离线读取 `data/` 现有固定文件，不联网：

- 新页面「链上扩展」：Base / Arbitrum 事件与月度走势、2026-10-01 截止余额 Top、交易所标签覆盖与冻结事件重叠、OFAC/cluster 冻结前定向流出（含剔除 Binance 热钱包口径）、BlockSec 快照对照。
- `/api/overview` 新增 `expansion` 字段（schema `evm_expansion_overview.v1`），由 `scripts/expansion_overview.py` 组装（按文件 mtime 缓存，缺失文件按块降级并写 `warnings`）。
- 新增下载端点：`/base-events.csv`、`/arbitrum-events.csv`、`/base-cutoff-balances.csv`、`/arbitrum-cutoff-balances.csv`、`/exchange-labels.csv`、`/exchange-outflows.csv`、`/expansion-overview.json`。
- 新增导入器 `scripts/import_dune_exchange_outflows.py`：从逐事件行重算总额，必须与 Dune 导出摘要逐位一致，否则报错终止；`<nil>` 按 0 处理并记录规则。
- 口径、降级与解释边界见 [expansion-dashboard.md](expansion-dashboard.md)；测试见 `tests/test_expansion_overview.py`（15 项，全部离线）。
