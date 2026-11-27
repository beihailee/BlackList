# 司法文书地址抽取（CourtListener RECAP，C4）

日期：2026-11-27
脚本：`scripts/collect_courtlistener_dockets.py`
数据：`data/raw/courtlistener/`（API 响应与 PDF 缓存，gitignored）、`data/observations/expansion/court_dockets.json`
结论：从 30 宗与加密冻结相关的联邦案件中解析 38 份文书，抽出 122 个唯一地址，其中 **50 个出现在我们的冻结表里、覆盖 17 宗案件**；交付版原来只有 6 宗手工案例。

## 1. 目的

C4 的遗留缺口是"只有 6 宗手工整理的案例，没有系统化 docket 抽取"。本轮用 CourtListener 的免费 RECAP API 做两步：

1. **系统枚举**：固定检索式覆盖稳定币民事没收、Tether/Circle 冻结诉讼、Tornado Cash 制裁；
2. **地址抽取**：下载 RECAP 存档里可得的 PDF，用 `pypdf` 抽文本，正则提取 EVM/TRON 地址，再与我们的地址表精确匹配。

## 2. 方法

```bash
cd BlackList_最终交付版
set -a; source .env; set +a     # 需要 COURTLISTENER_API_TOKEN
python3 scripts/collect_courtlistener_dockets.py --max-dockets 30 --max-docs 40
```

- 检索式（固定在脚本里）：`"stablecoin" AND "forfeiture"`、`"Tether" AND "blacklist"`、`"Circle" AND "freeze" AND "USDC"`、`"Tornado Cash" AND "sanctions"`。
- API：`https://www.courtlistener.com/api/rest/v4/search/?type=r`，免费额度 **5 请求/分钟、125/天**；脚本按 13 秒间隔节流，并把每个响应与 PDF 缓存到 `data/raw/courtlistener/`，重跑零 API 消耗。
- 抽取：`0x[0-9a-fA-F]{40}`（统一小写）与 TRON Base58 `T[1-9A-HJ-NP-Za-km-z]{33}`；每份文书记录 SHA-256。
- 匹配：EVM 地址直接与我们 Ethereum/Base/Arbitrum 地址表比对；TRON 地址与 `tron-aligned` 的 20 字节 hex 经 Base58Check 转换后比对。

## 3. 结果

| 指标 | 数值 |
| --- | ---: |
| 枚举到的案件 | **30** |
| 检索结果内嵌文书（可用 / 总计） | 38 / 39 |
| 已解析文书 | 38 |
| 抽出的唯一地址 | **122** |
| 落在我们冻结表的地址 | **50** |
| 覆盖案件数 | **17** |
| 命中行（地址 × 文书 × 链） | 60（Ethereum 34 / TRON 26） |

代表性案件（按命中数）：

| 案件 | 法院 | 抽出地址 | 命中 |
| --- | --- | ---: | ---: |
| United States v. All USDT | — | 20 | 3 |
| United States v. Approximately 1,288,389.76 USDT From Tron… | N.D. Cal. | 14 | — |
| United States v. Approximately 1,434,014.2999 USDT… | — | 14 | — |
| United States v. 698,482.2222 USDT Tokens | — | 12 | — |
| Rukthammachalern v. Tether Holdings | S.D.N.Y. | 20 | — |
| United States v. Approximately 50,221.254086 USDT | D. Puerto Rico | 5 | 3 |

完整逐条见 `data/observations/expansion/court_docket_addresses.csv`（案件、案号、法院、文书 ID、地址、链、文书 SHA-256）。

## 4. 解释边界

1. **不是完整 docket**：`documents_total` 只统计检索结果里内嵌的文书（含全文索引的），不是 PACER 上的全部文书；未上传 RECAP 的文书无法抽取。本次可用率 38/39 是检索命中的子集，不代表整体可得率。
2. **正则抽取有噪声**：PDF 中的合约地址、示例地址、代理地址也会被提取；我们只把"与本研究地址表逐字符一致"的记为命中，未命中的地址保留在报告里但不做推断。
3. **地址≠涉案主体**：文书列出的地址可能包含交易所热钱包、合约、甚至无关示例；命中只说明"该地址出现在该案件文书中"。
4. 只跑了前 2 组检索式：`--max-dockets 30` 在前两组就填满；如需覆盖 Circle/Tornado 案件，调大上限重跑（检索结果已缓存，额外消耗很小）。
5. 免费 API 的每日额度有限（125/天），大规模重跑前先确认额度。

## 5. 看板呈现

「链上扩展」页新增 **司法文书地址抽取（CourtListener RECAP）** 面板：案件/文书数、解析文书数、唯一地址数、命中地址数与覆盖案件数，以及按命中排序的案件表；命中明细可下载 `/court-docket-addresses.csv`，完整结构见 `/court-dockets.json`。
