# 课程交付复检

复检日期为 2026 年 11 月 24 日。启动、数据和证据的复检对象是本目录的课程交付版。

| 项目 | 复检结果 |
| --- | --- |
| 固定研究数据 | Ethereum 5,970 条，TRON 10,251 条。固定输入逐文件校验 SHA-256。跨链对照、Binance 匹配与看板数据在临时目录重建后逐字节一致。 |
| Ethereum 记录 | 根据合约配置核对代币合约、事件签名及地址字段，并检查全部日志是否落在固定区块范围。两家公开 Ethereum RPC 均复核固定边界和 5 组事件中的 15 条样本。 |
| TRON 历史数据 | 从 TronGrid 重查 12 条已确认回执和 4 个窗口边界区块，全部一致。回执与事件索引来自同一供应商。 |
| Binance 案例 | Ethereum 同一披露钱包有 2 条冻结日志，TRON 披露样本有 0 条匹配。两家 Ethereum RPC 对两笔交易的时间、区块哈希和事件位置重新核对，4 项一致。 |
| 扩展聚类、法院与追踪器审计 | `scripts/analyze_clusters_and_discrepancies.py` 纯标准库离线重建 `wallet_cluster_and_tracker_audit.json`，涵盖 91%–99% 批量聚类、329 个跨发行人双冻地址、6 宗联邦法院/DOJ 案件分层核验（含 *Van Loon* 90/90 与 DOJ 2.2536 亿美元案）以及主流公开追踪器差异量化。 |
| 两链持续采集 | 在独立副本上使用已有断点重跑一轮真实查询，两条链均成功。TRON 覆盖边界继续推进。该轮无新增合格样本供估算收录延迟。 |
| 前端及报告 | 使用 Vite 重建 React 看板并接入 7 个深度实证专题（含批量聚类、法院与 DOJ、追踪器对照），`verify_delivery.py` 7/7 全部通过。英文 IEEE PDF（10 页）、中文 IEEE PDF（9 页）与独立 HTML 报告全部同步。 |
| 回归测试 | 16 项通过，覆盖双源不一致、TRON 分页与重复、持久断点、延迟收录、标签日期、研究结果重建、跨链同时点余额抽样、滚动归档压实与检索，以及钱包聚类、*Van Loon* 90/90、DOJ 2.25 亿美元生命周期与追踪器差异审计。 |
| 同窗研究数据 | 2024-01-01 至 2026-10-01（33 个完整 UTC 月）共 13,647 条事件、99 条月度汇总、11,786 条期末地址记录，临时目录重建逐字节一致。 |

## 解压后验证

在解压得到的项目目录中执行：

```bash
python3 scripts/verify_delivery.py
python3 scripts/analyze_clusters_and_discrepancies.py
python3 -m unittest discover -s tests -v
python3 scripts/dashboard.py --live --port 8778 --open
```

浏览器打开 <http://127.0.0.1:8778>（离线快照模式去掉 `--live` 即可）。打包时保留同窗研究输入、固定历史快照、样本回执、验证摘要、应用源码和编译产物。每位接收者的实时采集断点在首次启动后单独生成。 [启动与答辩说明](delivery.md)

## 原归档分析的复现范围

原 Ethereum 归档清单中的 33 个派生文件（`data/recon/`、`data/derived/`、`data/samples/`）已全部随当前交付包一并提供并通过 SHA-256 逐字节核验，英文报告中的所有余额、发行人对比、敏感性分析、OFAC 匹配与 26 行人工签署表均可在包内直接查证。从原始日志重跑旧 67 项审计时，需另行恢复未打包的 `data/raw/` 原始缓存与归档 RPC 输入。 [原归档复现说明](reproduction.md)
