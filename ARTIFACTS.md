# 发布附件与数据包（ARTIFACTS）

本仓库的 Git 历史只保存**代码、配置、文档、报告、看板源码与构建产物、测试**；
`data/`（固定快照、观测产物、重建批次）**不入库**，由下面的数据包提供。

## 数据包

| 项 | 值 |
| --- | --- |
| 文件 | `pj/BlackList_最终交付版.zip`（与 `pj/BlackList_最终交付版/` 同源） |
| 大小 | 76,827,872 bytes（约 73 MiB） |
| SHA-256 | `2bff36f8dcbced140dd04850aa0afc0fdbd8b199d66086fdaccc00ab0f205add` |
| 生成时间 | 2026-11-24 |
| 内容 | `data/observations/`（30M）、`data/recon/`（31M）、`data/derived/`、`data/samples/`；**不含 `data/raw/`** |
| 说明 | 原归档 67 项审计需 `data/raw/` 原始缓存才能从零重跑；随包是派生核验文件 |

## 恢复方式

```bash
cd BlackList
unzip ../BlackList_最终交付版.zip -d _delivery
# 只取数据目录（代码/文档/看板已在 git 中）
cp -R _delivery/BlackList_最终交付版/data ./
rm -rf _delivery
```

或直接把 `BlackList_最终交付版/data/` 复制到仓库根目录（`data/` 已被 `.gitignore` 忽略）。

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
- 上面登记的 `BlackList_最终交付版.zip`（76,827,872 bytes，sha256 `2bff36f8…`）**保持原样**，是 v2 的冻结快照；v3 的变更清单与验证命令见 [docs/v3-changelog.md](docs/v3-changelog.md)。
- `data/` 仍不入库；v3 新增的观测产物在 `data/observations/expansion/`、`data/raw/{exchange_labels,sanctions,courtlistener}/`。

## v3.2.0 交付包（2026-12-04）

- 目录 / 版本：`pj/BlackList_v3/`，tag **`v3.2.0`**（在 `v3.0.0`、`v3.1.0` 之上并入看板 8 页重构、核心数据再分析、Dune 离线深度分析、`89.79% → 15.62%` 口径修正、`verify_analysis.py` 更名与 SUBMISSION/可复现文档）。
- 三个包（均不含 `.git/`、`.env`、`.venv/`、`dashboard/node_modules/`、缓存）：

| 包 | 用途 | 大小 | SHA-256 |
| --- | --- | ---: | --- |
| `BlackList_v3_final.zip` | 交作业/评审（代码+文档+看板 dist+81 测试+数据子集，**不含 IEEE 论文草稿**） | 64,352,370 bytes | `52564f4b01ae7e5b766ee560f6a12492d7a196e8e5e4542173b27db3c0e7d29f` |
| `BlackList_v3_code.zip` | 仅 git 跟踪的代码/文档/看板/测试（不含数据） | 6,217,091 bytes | `15ca0c517d9e601b8dad65619830b162d208fd46e103a135cd99160e3ed9c42e` |
| `BlackList_v3_full.zip` | 完整复现（含完整 `data/raw/`，供队友/深度复核） | 146,883,418 bytes | `42e6607a2277575794e1ded749ee52ea733dbcd76922d2092ce3f80a67618c98` |

- 恢复与验收（final 包解压后）：
  ```bash
  cd BlackList_v3
  python3 scripts/verify_delivery.py        # 7/7 PASS
  python3 -m unittest discover -s tests     # 81 项通过
  python3 scripts/dashboard.py --port 8778  # 8 个页面
  ```
- IEEE 论文（`docs/final-report-ieee*.pdf/tex`）为组内草稿，**不随 final/code 包分发**；看板「报告」链接指向 `docs/final-report.html`（v2 报告）。
- `BlackList_最终交付版.zip`（v2，76,827,872 bytes，sha256 `2bff36f8…`）保持原样，不受 v3 影响。
- 包差异：final 排除 `data/raw/courtlistener/`（29MB）与 `data/raw/sanctions/*.ftm.json`（366MB）；full 包含全部 raw；code 包无数据。
- 构建说明：包内 `ARTIFACTS.md` 是构建前快照，校验值以本表与发布页为准（zip 重建会改变 sha256）。

