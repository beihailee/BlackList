# 扩展可行性 spike：Base / Arbitrum / 公开 tracker API

日期：2026-11-27
分支：`feat/expansion`（从 `dev` 的 `v1.0-final` 派生）
目的：验证 W3（Base + Arbitrum）与 W6（tracker 对比）的最小技术前提，确认哪些数据可以直接获取、哪些需要归档/付费端点。

## 1. Base（chain_id 8453）

| 项 | 结果 |
| --- | --- |
| USDC 合约 | `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`（Circle 原生 USDC） |
| 事件 topic0（`Blacklisted(address)`） | `0xffa4e6181777692565cf28528fc88fd1516ea86b56da075235fa575af6a4b855`（与 Ethereum USDC 相同） |
| decimals | 6（`eth_call` 读 `0x313ce567` 返回 6） |
| 样本事件 | tx `0x32199c14ae4b605595c4eb0e9cc1be8ab2e976884441a2856516337dd1fe6229`，block `54,090,977`，log_index 0，2026-11-06 23:42:51 UTC，被冻结地址 `0x17e7b121c25c23e1b967bfda72b7b45caB5B51E5`，金额 357,995.172242 USDC |
| 链上复核 | 公共端点 `https://base-rpc.publicnode.com` 的 `eth_getTransactionReceipt` 返回 status=1，且该 tx 在 USDC 合约下恰好 1 条 `Blacklisted` 日志，topic0 匹配；区块头可取 |
| `eth_getLogs` 区间 | 公共端点**单次最多 50,000 块**（100,000 块返回 `exceed maximum block range: 50000`）；需要分页/专用 provider |
| 历史余额 | 对 2026-10-29 冻结的 `0x28C6c06298d514Db089934071355E5743bf21d60` 在 `block-1` 查询 `balanceOf` 返回 604,382,274 raw，与 tracker 金额一致 → 该公共端点在**该区块附近**可读历史状态；更早区块仍需验证/归档 provider |
| 结论 | **事件层完全可行**；余额层需分页 + 归档 provider 验证（不能假设所有历史块都能读） |

## 2. Arbitrum（chain_id 42161）

| 项 | 结果 |
| --- | --- |
| USDC 合约 | `0xaf88d065e77c8cC2239327C5EDb3A432268e5831`（Circle 原生 USDC） |
| 事件 topic0 | 同上 `0xffa4e618…b855` |
| decimals | 6 |
| 样本事件 | tx `0xbfd1e8f7799be7c003cfdf2c4267e4f6f464b427a7556f13e95b3faf803c5f0a`，block `526,039,142`，log_index 13，2026-11-20 20:41:30 UTC，地址 `0xb52Dc0c17918812324D019E74C22178B188230C6`，金额 4,188,964.660000 USDC |
| 链上复核 | 公共端点 `https://arb1.arbitrum.io/rpc` 的 receipt status=1，USDC 合约下 1 条 `Blacklisted` 日志，topic0 匹配 |
| `eth_getLogs` 区间 | 公共端点接受 5,000,000 块区间（测试窗口返回 3 条日志）；更早/更大区间需实测 |
| 历史余额 | `head-1,000,000` 的任意地址 `eth_call` 报 `missing trie node`（公共节点非归档）；但最近冻结区块 `block-1` 可读，说明有**有限状态保留窗口** |
| 结论 | **事件层可行**（注意分页/区间）；余额层需要归档 provider（Alchemy/QuickNode 等）或索引商；否则逐地址标 `archive_state_unavailable` |

## 3. 公开 tracker API（BlockSec USDC Freeze Tracker）

页面：<https://blocksec.ai/ja/usdc-freeze>
页面使用的公开 API（只读、无需登录）：

```
GET https://blocksec.ai/usdc-freeze/api/v1/events?limit=100&stablecoin=usdc
```

- `limit` 最大 100；返回字段包含 `chain_id`、`event_type`（freeze/unfreeze）、`target_address`、`amount`、`raw_event_name`、`tx_hash`、`block_number`、`block_timestamp`、`log_index`、`proposal_id` 等；
- 最近 100 条 USDC 事件中：Ethereum 75、Base 17、Arbitrum 8（说明三条链都有真实冻结活动，适合做 tracker 对比与链扩展）；
- 可作为 W6 的 tracker 快照来源之一；正式报告需保存原始响应 + 抓取时间 + sha256 + 定义说明。

## 4. 可行性结论与需要的资源

1. **Base + Arbitrum 事件采集可行**：合约/topic/decimals 已确认，公共 RPC 可验证 receipt/log；需要分页器与边界区块；
2. **余额不能假设免费可得**：Arbitrum 公共节点明确缺失历史 trie；Base 只验证了近期块。需要：
   - 归档 RPC（Alchemy/QuickNode/Ankr 等，按链申请）；
   - 或索引商（Dune/Flipside 等）导出截止余额；
   - 两者都没有时，逐地址标 `archive_state_unavailable`，不得写 0；
3. **tracker 对比有可复现入口**：BlockSec API 可直接抓取快照，但需固定时间点与定义；其他 tracker（MistTrack/Bitrace、TronScan、usdt.lawyer）需逐个确认是否有公开 API/页面。
4. **Dune**：Base/Arbitrum 的 CEX 标签与转账可用同一试用账号导出（见 `docs/dune-trial-plan.md`），但需先确认 curated CEX 数据集是否 gated。

## 5. 下一步

- W3：实现 `config/chains.json` + `scripts/backfill_evm_usdc.py`（分页 + 边界 + 样例复核）；先用 2024-01→2026-10 窗口拉 Base/Arbitrum 事件，再决定余额 provider；
- W2：按 `docs/dune-trial-plan.md` 启动 3 个试用账号的导出；
- W6：把 BlockSec API 纳入 tracker 快照器，并记录 `retrieved_at_utc` 与响应 sha256。

## 6. 实现验证（2026-11-27）

已实现 `config/chains.json` + `scripts/backfill_evm_usdc.py`（标准库、分页、边界区块、摘要、`--rpc`/`--page-blocks` 覆盖）。

- **Arbitrum 冒烟通过**：`--start 2026-11-15 --end 2026-11-22`，抓到 2 条 `freezing`：
  - `0xb5e2871bd8c3d338e71dbdeefad54e1f22bd824cde0547529be5a6f988edb57a`（block 525,645,546，地址 `0xdb084520…`）；
  - `0xbfd1e8f7799be7c003cfdf2c4267e4f6f464b427a7556f13e95b3faf803c5f0a`（block 526,039,142，地址 `0xb52dc0c1…`，与 BlockSec tracker 的 2026-11-20 冻结一致）。
  - 输出包含 `events.csv`、`boundaries.json`、`summary.json`、`manifest.json`（含 sha256）。
- **Base 冒烟受阻于公共 RPC**：`base-rpc.publicnode.com` 在连续请求下返回 403（限流），`base.drpc.org` 免费版 `eth_getLogs` 仅允许 100 块/次，`1rpc.io/base` 仅 50 块/次。结论：**Base 全量回填需要专用 provider**（Alchemy/QuickNode/Ankr 等，最好含归档）；代码已支持 `--rpc` 与 `--page-blocks`，接上 provider 即可跑。
- **余额层仍未验证**：Arbitrum 公共节点对较早区块报 `missing trie node`；Base 只验证近期块。截止余额需要归档 provider 或索引商，否则逐地址标 `archive_state_unavailable`。

下一步：申请 Base/Arbitrum 的 provider（含 archive），用 `--rpc` 跑完整 33 个月窗口；同时按 `docs/dune-trial-plan.md` 启动 Dune 试用导出。

## 7. 历史日志的免费端点限制（2026-11-27 实测）

Base / Arbitrum 的**最近**区块可以用免费公共 RPC 查事件，但**历史窗口（2024 起）属于 archive 请求**，免费公共端点会拒绝：

| 端点 | 实测返回 |
| --- | --- |
| `base-rpc.publicnode.com` | `Archive requests require a personal token` |
| `base-mainnet.public.blastapi.io` | `eth_getLogs ... up to a 10 block range` |
| `base.gateway.tenderly.co` | `maximum 1000 blocks without an access key` |
| `base.drpc.org` | `ranges over 100 blocks are not supported on free plan` |
| Blockscout `base.blockscout.com` | Cloudflare 403 |
| `arb1.arbitrum.io` | 单 topic 可大区间；但历史状态 `missing trie node`，且长时间连续请求会限流 |

因此 **Base/Arbitrum 的完整 33 个月回填必须有一个免费的带 key 端点**，不是"本地算力"问题：

- **Etherscan V2 免费 API key**（`https://etherscan.io/myapikey`，免费、无需卡）：一个 key 通过 `chainid=8453/42161` 同时覆盖 Base/Arbitrum 的历史 `getLogs`；已实现为 `--logs-source etherscan` / 自动读取 `ETHERSCAN_API_KEY`；
- **Alchemy 免费账号**（`https://dashboard.alchemy.com/signup`，免费版含 Full Archive Data）：用于历史 `balanceOf`（截止余额）与区块头；`config/chains.json` 已预留 `BASE_RPC_URL` / `ARBITRUM_RPC_URL`。

拿到 key 后命令：

```bash
ETHERSCAN_API_KEY=... python3 scripts/backfill_evm_usdc.py --chain base \
  --start 2024-01-01T00:00:00Z --end 2026-10-01T00:00:00Z
ETHERSCAN_API_KEY=... python3 scripts/backfill_evm_usdc.py --chain arbitrum \
  --start 2024-01-01T00:00:00Z --end 2026-10-01T00:00:00Z
```

## 8. 后续：Dune MCP 已跑通（2026-11-27）

Dune 官方 MCP 已接入 DSH（`mcp__dune__*`），因此 Base/Arbitrum 的**历史事件层不再依赖公共 RPC provider**：

- `cex.addresses` 可查：Ethereum 4,392 / Base 3,250 / Arbitrum 2,038 条；已导出 9,680 条带 `added_date` 的标签，见 `docs/dune-worklog.md`；
- `base.logs` / `arbitrum.logs` 可直接按 `topic0` 查 USDC `Blacklisted/UnBlacklisted`：33 个月窗口内 Base 529 条、Arbitrum 521 条；
- 因此 **Base/Arbitrum 事件回填改用 Dune 原始日志表**（脚本 `scripts/import_dune_evm_blacklist.py`，已导入 `data/observations/{base,arbitrum}/`）；
- 仍需 provider 的只剩 **Base/Arbitrum 任意历史区块的 `balanceOf`（截止余额）**；没有归档 provider 时逐地址标 `archive_state_unavailable`。
