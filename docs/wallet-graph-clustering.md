# 转账图聚类：共同对手方 + OFAC 实体纯度校验（C1）

日期：2026-11-27
SQL：`docs/dune-sql/wallet_graph_shared_counterparties.sql`（execution `01M8EHV2QAY3JGDT5V8WNPKFS0`）
脚本：`scripts/analyze_wallet_graph.py`
数据：`data/observations/expansion/wallet_graph.json`、`wallet_graph_shared_counterparties.csv`（gitignored）
结论：**图算法独立复现出 1 个纯度为 1.0 的 Lazarus Group 簇（5 个地址），另 1 个 13 成员簇主要由 Binance 热钱包对手方串起来，只能解释为"共用交易所通道"，不能断言同一实体。**

## 1. 目的

C1 的最后缺口是"没有转账图/社区发现聚类"。本轮做**共同对手方**（shared-counterparty）启发式：

1. 取 105 个冻结种子（OFAC 189 起点去重后 94 个 + 2026-10-29 集群 11 个）；
2. 每个种子取**冻结前 7 天**内所有直接转入/转出对手方；
3. 保留被 ≥2 个种子共同触碰的对手方；
4. 用并查集把共享对手方的种子连通成簇；
5. 用 OpenSanctions 的 OFAC 持有人名称（`holder_caption`）计算簇的**实体纯度**，作为外部校验。

## 2. 方法

```bash
cd BlackList_最终交付版
# 1) Dune（105 种子 × 7 天窗口，返回 >=2 种子共享的对手方）
export DUNE_API_KEY=...
python3 scripts/fetch_dune_sql.py --sql-file docs/dune-sql/wallet_graph_shared_counterparties.sql \
  --output data/observations/expansion/wallet_graph_shared_counterparties.csv
# 2) 聚类 + 纯度
python3 scripts/analyze_wallet_graph.py --execution-id 01M8EHV2QAY3JGDT5V8WNPKFS0 \
  --exclude-seeds 0x28c6c06298d514db089934071355e5743bf21d60
```

- 剔除 Binance 热钱包种子 `0x28c6…1d60`：它冻结前 7 天有 3.7 万笔转出，作为种子会把几乎所有地址连成一个巨簇（实测共享对手方从 3,156 降到 20）。
- 纯度 = 簇内主导实体人数 / 有实体标注的成员数；实体名来自 OpenSanctions 的 `CryptoWallet.holder` 关联到的持有人（如 "Lazarus Group"、"GARANTEX EUROPE OU"）。
- 对手方标签来自我们的 9,680 条 CEX 标签表。

## 3. 结果

**总体**：104 个种子、**20 个共享对手方**、**2 个簇、18 个被聚类的种子**（86 个未聚类）、平均实体纯度 **0.75**。

| 簇 | 成员 | 构成 | 共享对手方 | 有实体标注 | 纯度 | 主导实体 |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| #1 | 13 | 10-29 集群 9 + OFAC 4 | 18 | 4 | 0.50 | Mustafa Ayash（另有 CRYPTO HOME DMCC、Task Force Rusich） |
| #2 | **5** | OFAC 5 | 2 | 5 | **1.00** | **Lazarus Group** |

**簇 #2（Lazarus）是强验证**：5 个地址被 OpenSanctions 独立标注为 Lazarus Group，图算法仅凭"共享 2 个对手方"就把它们连成一簇，纯度 100%。其中 `0x098b716b…` 本身就是这 5 个种子之一（金额 8.61M），说明这些地址之间存在直接互转。

**簇 #1 要谨慎**：它把 9 个 10-29 集群地址与 4 个 OFAC 地址连起来，但共享对手方里排前两位的是 Binance 热钱包（`0x28c6…` 4 个种子、`0xdfd5…` 3 个种子）。也就是说，这条"跨队列联系"主要靠**共用交易所通道**，不足以支撑"同一实体"的结论；纯度 0.50 也印证了成员实体的异质性（Mustafa Ayash ×2、CRYPTO HOME DMCC、Task Force Rusich）。

## 4. 边界

1. **共同对手方 ≠ 同一控制**：两个地址都向同一个交易所热钱包转账，只能说明共用通道；交易所、混币器、OTC 柜台都会造成这种连接。
2. 窗口敏感性：本轮只用冻结前 7 天；更长的窗口会引入更多交易所流量，簇会变大但语义更弱。
3. 只覆盖直接转入/转出，没有做两跳（seed → cp → cp2）；两跳在以太坊上会迅速爆炸，需要更严格的剪枝。
4. 实体标注只覆盖"被 OpenSanctions 收录为受制裁钱包"的 94 个 OFAC 种子；10-29 集群的 11 个地址大多没有实体名，因此簇 #1 的纯度只基于 4 个有标注成员。
5. 剔除热钱包种子的做法会影响结果：不剔除时 3,156 个共享对手方、1 个 15 成员巨簇，说明"hub 主导"是这类启发式的主要风险，必须在报告中显式说明删除了哪个地址。

## 5. 看板呈现

「链上扩展」页新增 **转账图聚类（共同对手方，7 天窗口）** 面板：簇数、纯度、每簇成员/共享对手方/主导实体与主要对手方（含 CEX 标签），并注明剔除的热钱包种子；共享对手方明细可下载 `/wallet-graph-edges.csv`，完整结构见 `/wallet-graph.json`。
