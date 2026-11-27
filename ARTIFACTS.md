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
