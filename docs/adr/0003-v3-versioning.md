# ADR 0003 — 把当前工作树版本化为 BlackList_v3，保留 v2 交付包不动

- 状态：accepted
- 日期：2026-11-28
- 相关：`ARTIFACTS.md`、`docs/v3-changelog.md`、tag `v1.0-final` / `v3.0.0`

## 背景

队友在 2026-11-24 交付了 v2（导入仓库的提交 `5a6f83d`，tag `v1.0-final`），内容已完整进入 `feat/expansion` 分支。之后在 `feat/expansion` 上继续做了 23 个提交：Base/Arbitrum 事件与截止余额、交易所标签、冻结前定向流出、窗口敏感性、多名单制裁、法院文书、tracker 双向对账、转账图聚类，以及对应的看板与测试。

当时有三个容易混淆的东西：旧 `BlackList/`（无 `.git` 的 v1 备份）、v2 的冻结 zip（历史交付件，未随本仓库分发）、以及当前工作树。用户要求**不要覆盖既有 zip**、把当前版本命名为 **BlackList_v3**，并整理项目。

## 决定

1. **目录更名**：`pj/BlackList_最终交付版/` → **`pj/BlackList_v3/`**，作为唯一 git 工作树；`BlackList/` 保留为 v1 离线备份（无 `.git`）。
2. **打 tag `v3.0.0`**（annotated），指向当前 `feat/expansion` HEAD；版本语义 = v2 基线 + 扩展层，**不重写核心研究数据集**（Ethereum 5,970 事件、TRON 10,251 日志、同窗 33 月 13,647 事件、论文与图表均未改动）。
3. **v2 历史交付件不再分发**：其冻结快照仅保留在历史记录中；v3 的差异用目录 + tag + `docs/v3-changelog.md` 表达。
4. **数据策略不变**：`data/` 仍 `.gitignore`；扩展层新增产物在 `data/observations/expansion/` 与 `data/raw/{exchange_labels,sanctions,courtlistener}/`，带 execution id / SHA-256。
5. **文档路径同步**：新增与修改的文档统一用 `cd BlackList_v3`；`ARTIFACTS.md` 增加 v3 说明，zip 段保持历史原样。

## 后果

- 想复现 v2：`git checkout v1.0-final`（历史交付件不随仓库分发）；想复现 v3：`git checkout v3.2.1` + 按 README 下载数据包。
- 目录更名不影响 git（工作树路径与提交无关），但外部脚本/文档里硬编码旧路径的需要同步；本次已更新 6 份扩展文档。
- 以后若再发布（例如 v4），应新建 tag 与独立数据包，不覆盖 v2/v3 的冻结物。
