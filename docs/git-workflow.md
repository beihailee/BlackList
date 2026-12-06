# BlackList 版本管理约定

本文件规定本仓库从 2026-11 起的分支模型、提交规范、发布流程与禁令。目标是让每个可交付
的 `data/recon/<batch_id>/` 都能对应到唯一的、可复现的提交。

## 1. 仓库与身份

| 项 | 值 |
| --- | --- |
| 上游仓库 | `https://github.com/beihailee/BlackList.git`（`origin`） |
| 本地开发目录 | `BlackList/`（`data/`、`.env`、`.venv/` 均不入库） |
| 基线提交 | `3a59a20 docs: drop references to the removed .scratch issue tracker` |
| 基线标签 | `v0.1.0`（导入上游代码时的快照，便于随时回溯） |

首次克隆后设置身份与钩子（提交身份按自己账号填）：

```bash
git config user.name  "<你的名字>"
git config user.email "<你的邮箱或 GitHub noreply>"
git config core.hooksPath .githooks   # 启用提交规范与密钥/数据体检
git config pull.rebase true
```

## 2. 分支模型

```
main   上游 origin/main 的本地镜像，只做 fast-forward；本地不在 main 上提交
 │
dev    本地集成分支（当前开发主线）。功能、文档、数据脚本改动先合到这里
 │
 ├── feat/<topic>    功能：脚本、pipeline、新增分析
 ├── fix/<topic>     缺陷修复
 ├── docs/<topic>    文档、ADR、数据字典
 └── data/<topic>    采集参数、配置、批次变更
```

- `main` 只跟随上游：`git fetch origin && git switch main && git merge --ff-only origin/main`。
- 本地开发一律在 `dev` 或功能分支上；本地提交在上游获得写权限后再合入。
- 功能分支从 `dev` 切出，合回 `dev` 用 `git merge --no-ff`，保留合并记录，便于事后定位。
- 每次合入可交付版本前必须能复现结果（跑过 `--check` 或审计）。
- 分支名用小写短横线，例如 `feat/matching-gaps`、`fix/rpc-retry`。
- 合并后删除分支：`git branch -d feat/<topic>`。

## 3. 日常流程

```bash
# 1) 回到集成分支并同步
git switch dev
git fetch origin
git rebase origin/main        # 或 git pull --rebase

# 2) 切功能分支开工
git switch -c feat/matching-gaps

# 3) 小步提交（一个提交只做一件事）
git add <files>
git commit                    # 首行按第 4 节格式

# 4) 合回 dev
git switch dev
git merge --no-ff feat/matching-gaps
git branch -d feat/matching-gaps

# 5) 收尾：main 只跟随上游；dev 保持可运行
git switch main
git merge --ff-only origin/main
```

## 4. 提交信息规范

格式：`<type>(<scope>): <subject>`

| type | 含义 |
| --- | --- |
| `feat` | 新增能力（脚本、pipeline、分析层） |
| `fix` | 修复错误结果或运行失败 |
| `docs` | 文档、数据字典、ADR、README |
| `data` | 采集参数、配置、批次与快照变更 |
| `refactor` | 不改结果的结构调整 |
| `perf` | 性能优化（例如缓存、批量 RPC） |
| `test` | 校验、审计、样例测试 |
| `build` / `ci` | 依赖、构建、自动化 |
| `chore` | 杂项（不涉及结果） |
| `revert` | 回滚 |

要求：

- 首行 ≤ 72 字（脚本上限 100），中文可用，动词开头说清"做了什么"，句末不加句号。
- 禁止 `update`、`修改`、`fix bug`、`.` 这类无信息量提交。
- 影响结果表的提交，正文写清影响的 `batch_id` / `data_digest` / 文档。
- 关联说明用 `Refs: docs/known-issues.md §2`。

示例：

```text
feat(matching): 增加 unmatched 原因分层
fix(rpc): 参照端 429 时退避重试一次
docs(data-dictionary): 补 freezing 的排除规则
data(scope): 观察期截止区块改为 26,404,630
```

钩子 `.githooks/commit-msg` 会拒绝不合规的首行；`--no-verify` 只用于确有必要时。

## 5. Git 钩子

`.githooks/` 由仓库携带，需在克隆后手动启用一次：

```bash
git config core.hooksPath .githooks
```

| 钩子 | 作用 |
| --- | --- |
| `pre-commit` | 拦截 `.env` 等密钥文件、`data/` 数据、>25MB 文件、私钥块 |
| `commit-msg` | 校验第 4 节的提交信息格式与长度 |

绕过前提：`git commit --no-verify`，绕过属于例外，需在提交正文说明原因。

## 6. 禁忌清单

- **不提交** `data/`（原始快照、RPC 缓存、批次产物）；数据靠 `DATASET.md §5` 重建。
- **不提交** `.env`、任何 key/token、`.venv/`；密钥只放在本地 `.env`。
- **不提交**超大二进制（>25MB）；必须入库时用 Git LFS 并在 `docs/` 记录原因。
- 不提交个人 IDE 配置、`__pycache__/`、日志（`.gitignore` 已覆盖）。
- 不 `git push --force` 到 `main`；公共分支只允许 `--force-with-lease` 且先通知队友。
- 不改写已推送的历史；需要撤销用 `git revert`。

## 7. 与上游同步、推送

当前上游由队友维护，本地不允许直接推送时的推荐路线：

- **协作者**：`git push origin dev` / `git push origin v0.2.0`（main 走 PR 或合并）。
- **非协作者**：Fork 到个人账号，`origin` 指向 fork，`upstream` 指向上游：

```bash
git remote rename origin upstream
git remote add origin git@github.com:<你的账号>/BlackList.git
git push -u origin dev
```

同步上游：`git fetch upstream && git rebase upstream/main`，冲突解决后再合入 `dev`。

## 8. 冲突与回滚

- 冲突：rebase 时先 `git status` 看冲突文件，改完 `git add` 后 `git rebase --continue`；
  想放弃用 `git rebase --abort`。
- 回滚已提交内容：`git revert <sha>`（保留历史，安全）。
- 回滚未推送的本地提交：`git reset --soft HEAD~1`（改动回到暂存区）。
- 误提交大文件：`git rm --cached <file>` 后提交，历史里仍存在时再评估是否需要 `filter-repo`。

## 9. 标签与发布

- 版本号 `v<major>.<minor>.<patch>`，在即将交付的 `dev` 提交上打 annotated tag：
  `git tag -a v0.2.0 -m "v0.2.0: <本次交付内容>"`。
- 打标签前必须更新 `dataset_manifest.json`（`python scripts/build_dataset_manifest.py --write`）
  并确认 `--check` 通过，保证标签 ↔ 交付物可对应。
- 有写权限后推送：`git push origin dev && git push origin v0.2.0`；走 fork / PR 时把 tag 推到自己的 fork。
- 上游合并后，本地 `main` 用 `git fetch origin && git merge --ff-only origin/main` 对齐。

## 10. 本地备份

上游暂不可推送期间，建议定期做一次离线备份：

```bash
git bundle create ../BlackList-$(date +%Y%m%d).bundle --all
```

需要恢复时 `git clone ../BlackList-20261122.bundle BlackList-restored`。
