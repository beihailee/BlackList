# 可复现性说明（给别人 clone 之后怎么跑）

本项目的复现分三层。**GitHub 仓库只放代码/文档/看板/测试，不放数据与密钥**；数据通过 Release 附件提供。
这样任何人 `git clone` 后都能在离线状态复现"结果与看板"，需要重新采集时才需要自己的 API key。

## 1. 三层复现

| 层级 | 需要什么 | 能做什么 | 是否需要 key |
| --- | --- | --- | --- |
| **T0 · 离线复现（推荐给评审）** | 仓库 + Release 附件 `BlackList_v3_final.zip`（约 64 MB，含数据子集与 Dune 全量 Tornado 历史） | `verify_delivery.py` 7/7、81 项测试、启动看板（8 个页面）、所有研究数字 | ❌ 不需要 |
| **T1 · 重跑离线分析** | T0 + 少量原始快照（`data/raw/exchange_labels`、`data/raw/sanctions/*.csv`、`data/raw/dune-exports` 小文件） | 重新生成扩展层 JSON、重算制裁匹配/图聚类/核心数据再分析 | ❌ 不需要 |
| **T2 · 重新采集** | 自己的端点与 key（`.env`，见 `.env.example`） | 实时采集 ETH/TRON、TronGrid 重取、CourtListener 抓取、OpenSanctions 下载、Dune 查询 | ✅ 需要 |
| **T3 · 从零重建核心集** | 归档 RPC + Etherscan + 固定快照 | 按 `DATASET.md` §5 重建 v1 核心批次（冷跑约 2 小时） | ✅ 需要 |

## 2. GitHub 上传什么

### 2.1 仓库（git）

只提交 git 跟踪的内容（当前 270 个文件、13MB）：

```
scripts/  docs/  tests/  dashboard/（源码 + dist）  config/  *.md  .env.example  .githooks/
```

`data/` 在 `.gitignore` 中，**不会**被提交；`.env` 同样被忽略，仓库里只有 `.env.example`。

### 2.2 Release 附件（数据）

在 GitHub 的 `Releases` 页面为 tag `v3.2.0` 上传：

| 附件 | 大小 | 内容 |
| --- | ---: | --- |
| `BlackList_v3_final.zip` | 约 64 MB | 完整可运行目录：代码 + 文档 + 看板 dist + 81 项测试 + 数据子集（recon/observations/derived/samples + 交易所标签 + 制裁钱包表 + Dune 导出含 Tornado 全量历史）；离线可重跑 `analyze_dune_exports.py`；不含 IEEE 论文草稿 |
| `BlackList_v3_full.zip`（可选，已打包） | 约 147 MB | 完整 `data/raw/`（法院 PDF、OpenSanctions 原始 FTM、Dune 导出）；只有要重抓法院/制裁原始快照或完整复现时才需要 |
| `BlackList_v3_code.zip`（可选） | 约 6 MB | 仅 git 跟踪的代码/文档/看板/测试，不含数据 |

评审最省事的路径是 **只下载 `BlackList_v3_final.zip`**，解压即用，不需要任何 key。

## 3. 评审者的操作步骤（README 已写）

```bash
git clone <repo> BlackList_v3
cd BlackList_v3
# 下载 Release 里的 BlackList_v3_final.zip 并解压覆盖（或直接解压它）
unzip BlackList_v3_final.zip -d .
python3 scripts/verify_delivery.py          # 7/7 PASS
python3 -m unittest discover -s tests       # 81 项通过
python3 scripts/dashboard.py --port 8778    # http://127.0.0.1:8778
```

## 4. 需要 API key 的部分（可选）

| 用途 | 变量（`.env`） | 免费额度/说明 |
| --- | --- | --- |
| Ethereum/Arbitrum/Base 归档查询 | `ETHEREUM_ARCHIVE_RPC_URL`、`BASE_RPC_URL`、`ARBITRUM_RPC_URL`（Alchemy 等） | 免费档足够离线重算；`eth_getLogs` 区间受限 |
| 第二来源（Arbitrum 全量） | `ETHERSCAN_API_KEY` | 免费 3 req/s、100k/day |
| TRON 事件重取 / 实时 | `TRONGRID_API_KEY`（`TRON_API_URL` 可覆盖） | 免费档易 429，已内置限速 |
| Tracker 快照 | `TRONSCAN_API_KEY` | 免费分页 100/页 |
| 法院文书 | `COURTLISTENER_API_TOKEN` | 免费 5/min、125/day |
| Dune（定向流出/标签/图聚类） | `DUNE_API_KEY` | 本项目在 7 天试用期内执行；试用已结束，**重跑需新账号** |

> 密钥只写在 `.env`（600 权限、被 gitignore）。**永远不要提交 `.env`**；若曾出现在对话/日志里，建议轮换。

## 5. Dune 数据怎么算"可复现"

Dune 查询结果已作为**固定产物**落盘（`data/observations/expansion/*.csv`、`*.json`），每个都带：

- `docs/dune-sql/*.sql` 的 SQL 文件与 SHA-256；
- 执行时的 `execution_id`（Dune 平台可查）；
- 导入脚本会与 Dune 摘要逐位核对（不一致即失败）。

因此即使没有 Dune key，第三方也能：
1. 用落盘 CSV 复现全部分析与看板；
2. 用 SQL + execution ID 在 Dune 上核对或重跑（需要账号）。

## 6. 为什么不用 Git LFS 把数据放进仓库

- 数据子集 87MB、raw 533MB，进入 git 历史会永久膨胀且 clone 变慢；
- Release 附件不受 git 历史影响，可单独更新/校验；
- 数据文件均带 SHA-256（`dataset_manifest.json` 与各 block 的 manifest），完整性可验证。

## 7. 如果只想要代码

`BlackList_v3_code.zip`（约 6 MB）是纯 git 跟踪内容，适合课程代码查重/提交；不含数据，运行分析前需按第 2.2 节补数据。
