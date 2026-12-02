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

## v3.1.0 交付包（2026-12-02）

- 目录：`pj/BlackList_v3/`（git 工作树，tag `v3.1.0`）；在 `v3.0.0` 基础上并入解冻后资金去向、L2 冻结前转出、交易所实体归因、逐日曲线、provenance/刷新修复与两张答辩图，并把 v3 内容同步进 IEEE 中英文报告（**草稿**）。
- 交付包：`pj/BlackList_v3_delivery.zip`（186,822,190 bytes，sha256 `01867256…5e53`）
  - 内容：仓库快照（代码、配置、文档、报告 PDF、看板源码与构建产物、测试）+ `data/`（`observations/`、`recon/`、`derived/`、`samples/`、`raw/` 中的扩展层缓存），1,531 个文件、解压 686,296,382 bytes；不含 `.git/`、`.env/`、`.venv/`、`dashboard/node_modules/`。
- 恢复与验收：解压后 `cd BlackList_v3 && python3 scripts/verify_delivery.py`（7/7 PASS）、`python3 -m unittest discover -s tests -v`（81 项）。
- `BlackList_最终交付版.zip`（v2，76,827,872 bytes，sha256 `2bff36f8…`）仍保持原样，不受 v3 影响。

### 校验

| 项 | 值 |
| --- | --- |
| 文件 | `pj/BlackList_v3_delivery.zip` |
| 大小 | 186,822,190 bytes（约 178 MiB） |
| 解压后 | 686,296,382 bytes / 1,531 个文件 |
| SHA-256 | `01867256f03c78f446845291fea9c74e7834165ad89664cee15d049937685e53` |
| 构建命令 | `zip -r -q -y BlackList_v3_delivery.zip BlackList_v3 -x 'BlackList_v3/.git/*' -x 'BlackList_v3/.env' -x 'BlackList_v3/.venv/*' -x 'BlackList_v3/dashboard/node_modules/*' -x 'BlackList_v3/.scratch/*' -x 'BlackList_v3/.screenshots/*' -x '*/__pycache__/*' -x '*/.DS_Store'` |
| 构建顺序 | 先打 tag `v3.1.0` 并生成 zip，再回填本节校验值；包内 `ARTIFACTS.md` 是构建前快照，校验值以本表为准（zip 每次重建都会改变 sha256）。 |

