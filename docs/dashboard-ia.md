# 看板信息架构（2026-12-02 重构）

目标：不再按版本（v2 基础 / v3 扩展）切块，而是按**研究流程**组织：数据 → 规模 → 模式 → 流向 → 实时 → 边界。所有页面共用同一套固定快照与 API。

## 1. 新导航（8 项）

| 顺序 | 页面 | 回答的问题 | 数据来源 |
| --- | --- | --- | --- |
| 1 | **项目总貌** | 项目整体做了什么、七条反馈逐条对应什么证据、六条核心发现、边界 | `/api/overview`（aligned/study/expansion 全部块） |
| 2 | **数据与验证** | 用了哪些数据集、规模与窗口、六项核验状态、时间戳语义、降级警告 | `expansion.core_relabeled` / `second_source` / `tracker_coverage` / `tron_crosscheck` / `lambda_summary` |
| 3 | **冻结规模与分布** | 33 个月趋势、销毁、期末余额、截止余额、跨链对比 | `aligned_study`、`expansion.chains` |
| 4 | **冻结-解冻模式** | 批量聚类、双发行人、生存曲线、按地址类型持续性、制裁与法院、tracker 差异 | `cluster_tracker_audit`、`core_relabeled`、`court_filings` 等 |
| 5 | **资金流向与外部对照** | 交易所标签/定向流出/实体归因/逐日曲线、图聚类、解冻后流向、多名单、RECAP docket、TronScan 对账、L2 覆盖 | `expansion.*` |
| 6 | **实时监测** | ETH/TRON 采集进程、滚动归档、公开名单告警 | `/api/overview.live`、`rolling_archive` |
| 7 | **边界与政策** | 能回答/不能回答、8 条结构性边界、8 条政策-技术建议（每条挂数据） | `core_relabeled`、`sanctions_multi_list`、`tracker_coverage` 等 |
| 8 | **地址检索** | 任意地址的跨层档案与时间线 | `recon.explorer` |

## 2. 各页面如何避免"补丁感"

1. **项目总貌**是唯一讲"全局叙事"的页面：七条反馈对照表 + 六条核心发现 + 验证条 + 边界摘要；
2. **数据与验证**把此前散落在 Expansion 的"第二来源 / TRON 重取 / tracker / 降级提示"集中成独立页面；
3. **边界与政策**把 `known-issues` 的 8 条边界与 deck 第 5 页的政策建议合并，每条建议直接挂 v3 数字；
4. 其余四个专题页只保留各自的实质内容，标题改为主题名（不再出现"扩展层/v2/v3"字样）。

## 3. 数据约定

- 研究层：固定在同窗快照（2024-01-01 → 2026-10-01），**不随实时事件更新**；
- 监测层：`monitor_ethereum.py` / `monitor_tron.py` 只采集新事件，滚动归档单独展示；
- 每个分析块带 `generated_at_utc` / `refreshed_at_utc` / `data_as_of_utc` 与 source SHA / execution ID；
- `verify_analysis.py` 仅做可复现性验证，默认不写归档。

## 4. Phase 2（2026-12-02 已完成）

已把"数据与验证"相关面板从「资金流向与外部对照」迁出，集中到「数据与验证」：

| 迁移到「数据与验证」 | 说明 |
| --- | --- |
| 离线降级提示 | 缺失文件时按块提示 |
| Base/Arbitrum 核心指标条 | 1,050 事件、858 截止地址、4,420,207.53 USDC、9,680 标签 |
| Base/Arbitrum 事件与截止状态 | 逐链事件/区块范围/截止块/零余额/合计/完整性 |
| 月度事件走势 | L2 加黑/移除按月 |
| TRON USDT 同窗重取复核 | 9,013 条 + 回执 16/16 + 文档基准对照 |
| 单一来源复核（第二提供方） | Arbitrum 521/521、Base 66/66 |
| Base/Arbitrum 截止余额 Top 5 | 归档 eth_call 明细 |
| TronScan 覆盖对照 | 88.39% / 反向残差 0 / 逐年 |
| BlockSec 追踪器快照 | 最近 100 条外部交叉核对 |

「资金流向与外部对照」现在只保留 10 个分析面板：交易所标签覆盖、标签重叠、定向流出、实体归因、解冻后流向 & L2 冻结前、逐日曲线 & 充值地址身份、图聚类、窗口敏感性、法院 docket、多名单制裁。

代码层面：新增 `views/expansionShared.tsx`（共享 helpers 与表格组件）与 `views/DataPanels.tsx`（迁出的验证面板），`ExpansionView.tsx` 从 1,436 行降到 858 行，DataView 组合两者。
