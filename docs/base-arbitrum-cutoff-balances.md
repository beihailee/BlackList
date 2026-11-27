# Base / Arbitrum 截止余额（2026-10-01 UTC）

日期：2026-11-27
脚本：`scripts/collect_evm_cutoff_balances.py`
数据：`data/observations/{base,arbitrum}/cutoff_balances.csv`（gitignored）

## 1. 口径

- 事件：Dune 导入的 Base / Arbitrum USDC `Blacklisted` / `UnBlacklisted`，窗口 2024-01-01 → 2026-10-01；
- 截止时点：**2026-10-01T00:00:00Z**，取严格早于该时刻的最后一个区块：
  - Base：区块 **52,011,726**，区块时间 2026-09-30 23:59:59 UTC；
  - Arbitrum：区块 **510,496,863**，区块时间 2026-09-30 23:59:59 UTC；
- 用事件序列重建每个地址的最后状态；只对截止时仍为 `blacklisted` 的地址查询余额；
- 余额来源：Alchemy 归档端点 `eth_call` → `balanceOf(address)`；USDC 6 位小数。

## 2. 结果

| 链 | 截止时仍冻结地址 | 查询成功 | 零余额地址 | 非零地址 | 合计 USDC |
| --- | ---: | ---: | ---: | ---: | ---: |
| Base | 434 | 434 | 411 | 23 | **2,371,161.958595** |
| Arbitrum | 424 | 424 | 413 | 11 | **2,049,045.572160** |

Top 5（Base）：

| 地址 | 余额（USDC） |
| --- | ---: |
| `0xdcf282000dfd0f5c04c41b258c452748e7d2ad97` | 443,589.000000 |
| `0x246ad63418848c22df091d5e3409faba68a34380` | 365,000.002399 |
| `0x324f99b1a09ad378d4b6372be7632105ddeeac56` | 240,667.241521 |
| `0xa01c6a115fa2779b1c740521b5362dac472f4e04` | 206,000.000000 |
| `0x78439bf19ba8346ac941930abf8bb0ce9242891b` | 180,000.000000 |

Top 5（Arbitrum）：

| 地址 | 余额（USDC） |
| --- | ---: |
| `0xbea68d2d1f0dd9a46d7a0aa33e8e1dbb17427922` | 1,162,469.419888 |
| `0xd69b944680b749d1d048873d6b61745bed146846` | 349,905.145134 |
| `0xcc47af4deb357882331e0776f0d7a7a495a40bfa` | 300,000.006000 |
| `0xc12986eb140ecc92b11d897661f66768e021294e` | 151,795.767090 |
| `0x9bb44f1803dedacfa7c1d913c3f75e4accd0e4c2` | 65,849.395278 |

## 3. 解释边界

- **绝大多数截止时仍冻结的地址余额为 0**（Base 411/434、Arbitrum 413/424）；非零余额高度集中（Base 23 个、Arbitrum 11 个）。
- 这是**截止时余额（D2 类口径）**，不是冻结时 D1；不能与 Ethereum D2 直接相加或比较，必须声明链与 USDC 范围。
- 状态只根据 2024 起的事件重建；观察期开始前已冻结且窗口内无事件的地址不在本表（与 Ethereum 的 29 个 pre-window 地址类似，需单独登记）。
- USDC 在本数据中未出现 `destruction` 事件；若有 burn 需要单独处理。
- 不做 USD 换算；金额单位是 USDC token。

## 4. 验证

- Alchemy 连通性与归档检查（已验证）：
  - Base block 53,264,359 `0x28c6…1d60` → 604,382,274 raw（与公共节点一致）；
  - Arbitrum block 526,039,141 `0xb52d…30c6` → 4,188,964,660,000 raw（与公共节点一致）；
- 本次截止查询全部成功（434/434、424/424），无 `unavailable`。
- 摘要与 sha256 见 `data/observations/{base,arbitrum}/cutoff_balances_summary.json` 与 `cutoff_balances_manifest.json`。

## 5. 复现

```bash
cd BlackList
set -a; source .env; set +a
python3 scripts/collect_evm_cutoff_balances.py --chain base --workers 8
python3 scripts/collect_evm_cutoff_balances.py --chain arbitrum --workers 8
```

`.env` 需要 `BASE_ARCHIVE_RPC_URL` / `ARBITRUM_ARCHIVE_RPC_URL`（Alchemy 免费版含 Full Archive Data；不要把 key 写进仓库）。
