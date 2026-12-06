# 发布附件与数据包（ARTIFACTS）

本仓库的 Git 历史只保存**代码、配置、文档、报告、看板源码与构建产物、测试**；
`data/`（固定快照、观测产物、重建批次）**不入库**，由 GitHub Release 的数据包提供。

## 数据包（GitHub Release）

| 项 | 值 |
| --- | --- |
| 文件 | `BlackList_v3_data.zip`（Release 附件，tag `v3.2.1`） |
| 大小 / SHA-256 | 58,006,665 bytes / `8ff2dafb…26fc6b`（完整校验见仓库根 `CHECKSUMS.sha256`） |
| 内容 | `data/observations/`、`data/recon/`、`data/derived/`、`data/samples/`、`data/raw/` 的扩展层缓存 |
| 恢复 | 解压到仓库根目录即可（README 第 2 步） |

## 验收

```bash
cd BlackList
python3 scripts/verify_delivery.py          # 离线验收
python3 -m unittest discover -s tests -v    # 16 项回归测试
python3 scripts/dashboard.py --port 8778    # 离线看板
```

## 版本关系

- `v0.1.0`：上游 `3a59a20` 基线（Ethereum-only 归档版起点）。
- `v1.0-final`：最终交付版（Ethereum + TRON、同窗 33 个月、实时看板、深度分析与报告）。
- 后续扩展（交易所标签、Base/Arbitrum、聚类、链下匹配等）在 `v1.0-final` 之上按分支推进。

## 注意

- 数据包版权/许可遵循仓库根目录 `LICENSE`（仅课程评审与非商业学术研究复用）。
- 本节记录的 sha256 用于校验数据包未被改动；换包须更新本文件。

## v3 版本（2026-11-28）

- 当前工作版本是 **`pj/BlackList_v3/`**（git 工作树，tag `v3.0.0`）：在 v2 交付内容之上增加扩展层（Base/Arbitrum 事件与截止余额、交易所标签、冻结前定向流出、窗口敏感性、多名单制裁、法院 docket、tracker 对账、转账图聚类）与看板「链上扩展」页。
- v2 的冻结快照（历史交付件）不再随本仓库分发；v3 的变更清单与验证命令见 [docs/v3-changelog.md](docs/v3-changelog.md)。
- `data/` 仍不入库；v3 新增的观测产物在 `data/observations/expansion/`、`data/raw/{exchange_labels,sanctions,courtlistener}/`。

## v3.2.1 发布与复现包（2026-12-06）

- 目录 / 版本：`pj/BlackList_v3/`，tag **`v3.2.1`**；本版只做发布整理——仓库/数据/完整包三者统一命名与校验，代码与研究数字不变。
- 三个产物（均不含 `.git/`、`.env`、`.venv/`、`dashboard/node_modules/`、缓存）：

| 产物 | 给谁 | 内容 | 大小 | SHA-256 |
| --- | --- | --- | ---: | --- |
| `BlackList_v3_repo.zip` | GitHub 仓库/评审 | 仅 git 跟踪代码/文档/看板/测试，**不含数据与 IEEE 草稿** | 约 6 MB | 见仓库根 `CHECKSUMS.sha256` |
| `BlackList_v3_data.zip` | 助教/评审（Release 附件） | 数据包：recon/observations/derived/samples + exchange_labels + sanctions 钱包表 + dune-exports | 约 58 MB | 同上 |
| `BlackList_v3_full.zip` | 队友（写 report） | 完整项目：仓库全部内容 + 完整 `data/raw/` | 约 147 MB | 同上 |

- 助教复现：`git clone` → 解压 `BlackList_v3_data.zip` 到仓库根目录 → `verify_delivery.py`（7/7）、`unittest`（81 项）、`dashboard.py`（8 页），无需任何 key。
- 队友写 report：解压 `BlackList_v3_full.zip` 即可本地运行；方法/口径/结果/边界见 `docs/` 与 `SUBMISSION.md` §4。
- 校验值统一登记在仓库根 `CHECKSUMS.sha256`（发布后生成，包内 `ARTIFACTS.md` 为构建前快照，不含自身 SHA）。
- v2 冻结快照（76,827,872 bytes）为历史交付件，未随本仓库分发。

