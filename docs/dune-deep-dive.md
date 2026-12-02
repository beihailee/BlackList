# 基于 Dune 离线导出的深度分析（2026-12-02）

输入：`data/raw/dune-exports/` 下 10 个 CSV（见 `docs/dune-exports-2026-12-02.md`）。
脚本：`scripts/analyze_dune_exports.py` → `data/observations/expansion/dune_deep_dive.json`
与 `tornado_matched_addresses.csv`。

## 1. 资金去向：41,584 个对手方，82% 的金额仍是"未标注的零售地址"

202 个冻结种子在各自冻结前 30 天（单笔 ≥100 USDT/USDC、剔除 Binance 热钱包种子）共：
**41,584 个对手方、162.7 亿单位**。按标签归因：

| 类别 | 金额占比 | 说明 |
| --- | ---: | --- |
| 未标注 | **82.47%** | 绝大多数是普通用户地址，链上没有可识别标签 |
| 交易所充值地址 | **12.44%** | Kraken 990.0M（6.09%）、Coinbase Prime 345.9M（2.13%）、Coinbase 276.3M（1.70%）、FalconX、Bitfinex、Copper… |
| 交易所热钱包 | 3.17% | Binance 380.5M（2.34%）、Matrixport 82.0M |
| DEX（sushiswap 等） | 0.99% | sushiswap 101.4M（0.62%）、Uniswap 59.9M |
| 借贷（aave 等） | 0.37% | aave 60.0M |

- **可识别金额覆盖 17.53%**：即使叠加交易所充值地址、热钱包、DEX、借贷标签，仍只有约六分之一；
  这与"只算直接转出 + 零售地址无法标注"的口径一致，不能把 82% 当作"无风险"。
- OFAC 队列只有一个对手方维度：**7 个对手方、2,567 万**，99.99% 未标注——与"A 类地址冻结前基本不动"一致。

## 2. Tornado Cash：制裁之后仍在用，且接近冻结时点

对 614,196 条 Tornado 存取记录与项目地址（3,753 个 Ethereum 冻结地址 + 105 个种子）匹配：

- **35 个地址命中**（33 个 EOA + 2 个 router/relayer，后者是合约活动，需剔除）；
- EOA 合计 **169 次存款、134 次取款**；
- **16 个 EOA 在 2022-08-08 OFAC 制裁之后仍有 Tornado 活动**；
- **6 个 EOA 在 2025-03 除名（Van Loon）之后仍有活动**；
- **16 / 26 个有冻结时间代理的地址，最后一次 Tornado 活动发生在冻结前 90 天内**；
- EOA 事件年份：2019:7、2020:26、2021:53、2022:10、2023:66、2024:6、**2025:16、2026:119**——
  2026 年反而出现高峰（含 48 次存款、64 次取款集中在 7–11 月）。

**解读**：至少在这些最终被发行方冻结的地址上，混币器使用没有因制裁而停止；部分地址在冻结前不久仍在充值/提现。
需要谨慎：这些地址被冻结不等于其一定违法；Tornado 也有合法隐私用途；router/relayer 的行已剔除。

## 3. 冻结地址的合约与诈骗画像

- **549 个冻结地址是合约**（54 个项目）：Tornado Cash 49、1inch 11、Uniswap 5、Lido 2……
  → 发行方冻结的不只是个人地址，还包括 DEX 路由、混币器池子等基础设施；
- 90 个有 Dune 标签的冻结地址中：DEX 9、托管 8、**诈骗 3、黑客 3**、治理 3、CEX 2；
- 具体诈骗/黑客标签示例：`ChainSwap Hacker`（eda506…）、`Fake_Phishing4940`、`Fake_Phishing6147`；
- 按币种统计冻结地址：USDT / USDC 分别覆盖（见 JSON `frozen_token_address_counts`）。

## 4. 跨链桥：30 天窗口内没有直接桥转账

用 121 个桥地址标签（0x、Hop、Across 等）匹配 41,584 个对手方：**0 条直接转账**。
说明这些种子在冻结前 30 天没有直接把稳定币打进桥合约；跨链转移若存在，应发生在更早或经中间地址
（两跳口径，见 `docs/exchange-outflow.md` §7 的双重计数限制）。

## 5. 标签来源覆盖

| 来源 | 数量 | 用途 |
| --- | ---: | --- |
| 交易所充值地址（`cex.deposit_addresses`） | 2,352 个对手方 | 判断资金是否进入交易所托管、以及哪家 |
| 交易所热钱包（自有 9,680 条） | 5 个对手方 | 交易所自持地址 |
| Dune 通用标签（`labels.owner_addresses`） | 174 个对手方 | DEX/托管/CEX/桥/诈骗 |
| 桥标签（`addresses_ethereum.bridges`） | 121 个地址 | 跨链桥识别 |

## 6. 口径与边界

1. 只覆盖 Ethereum、冻结前 30 天、单笔 ≥100 单位的直接转出；不含间接路径与更早窗口。
2. 未标注 ≠ 无风险：82% 的金额是零售地址，链上无法识别。
3. Tornado 的 `recipient = 0x0` 行（775 条）是解码缺值；router/relayer（≥100 次事件）单独剔除。
4. 冻结时间代理用 aligned study 的 `last_transition_time_utc`（最后一次状态变化），不是精确冻结时刻。
5. 这是 2026-12-02 的静态快照；之后 Dune 标签更新不会反映。

## 7. 复现

```bash
cd BlackList_v3
python3 scripts/analyze_dune_exports.py
```
