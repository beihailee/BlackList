# 最终提交说明（SUBMISSION）

项目：**Observable Stablecoin Blacklist Events — Measurement, Persistence and Boundaries**
课程：HKUST MSBD 5017 Topic 8 · PENG Beining / CHANG Juxiao / LI Mingzheng
版本：**BlackList_v3**（tag `v3.2.0`，在 v2 交付基础上完成 feedback 后的改进）

---

## 1. 一句话

一个可审计的跨链稳定币冻结事件数据库：Ethereum（6.4 年，5,970 事件）+ TRON（10,251 事件）+ Base/Arbitrum（1,050 事件，USDC），
在此基础上回答"冻结冻到了谁的钱、冻结前资金去哪、解冻后是否回流、公开数据能/不能回答什么"。

## 2. 目录结构

```
BlackList_v3/
├── README.md                 # 快速上手（运行、数据、测试）
├── DATASET.md                # 数据集说明卡（v1 核心口径）
├── ARTIFACTS.md              # 发布附件与数据包说明
├── SUBMISSION.md             # 本文件：交作业说明
├── GLOSSARY.md               # 术语表
├── docs/                     # 40+ 份方法/口径/边界文档（含 Dune SQL、图、ADR）
├── scripts/                  # 53 个采集/重建/分析/看板脚本（stdlib + pandas）
├── dashboard/                # React + Vite 看板源码与构建产物
├── tests/                    # 81 项离线单元测试
├── config/                   # 合约、链、生命周期的固定配置
├── data/                     # 数据（不入 git，见第 5 节）
├── 启动审核看板.command        # macOS 双击启动看板
└── .env.example              # 端点与 API key 模板（不含密钥）
```

## 3. 快速运行（离线，Python 3.10+）

```bash
cd BlackList_v3
python3 scripts/verify_delivery.py          # 交付验收：7/7 通过
python3 -m unittest discover -s tests       # 81 项测试通过
python3 scripts/dashboard.py --port 8778    # 打开 http://127.0.0.1:8778
```

看板共 8 个页面：**项目总貌 / 数据与验证 / 冻结规模与分布 / 冻结-解冻模式 / 资金流向与外部对照 / 实时监测 / 边界与政策 / 地址检索**。
实时模式（`--live`）只覆盖 Ethereum + TRON 的事件采集，不改变研究结论。

## 4. 研究结论（报告与答辩可直接引用）

1. **冻结几乎全部落在个人钱包**：D1（冻结瞬间）97.73%、D2（期末）99.39% 在 EOA；全部合约合计仅 2.24% / 0.61%。
2. **除名不等于放行**：Tornado 合约 48/49 在 2025-03 Van Loon 除名后解冻（中位 959 天）；Van Loon 批次解冻后 8/8 有记录地址转出，95.87% 流向交易所、全部为热钱包、中位 24.66 小时。
3. **批量执法覆盖绝大部分金额**：同一 UTC 日多地址冻结占 91.3% 事件、94.0% 的 D1 金额。
4. **冻结前资金确实流向交易所**（集群 30 天 47.03%，剔除 Binance 热钱包 15.62%），但**没有临冻结脉冲**；Kraken 充值地址 6.09%、Binance 热钱包 2.34%。
5. **只看 OFAC 会漏掉大量名单**：TRON 908 个冻结地址命中任意名单，574 个仅出现在非 OFAC 名单（IL MOD 为主）。
6. **公开 tracker 不可作为权威**：TronScan 覆盖 88.39%、反向残差 0、2026 年降至 80.21%、0 条解冻记录。
7. **混币器使用在制裁后仍在继续**：33 个 EOA 用过 Tornado，16 个在 2022 制裁后仍活跃、6 个在 2025 除名后仍活跃，2026 年仍有 119 次事件。
8. **跨链冻结是同一地址的同步执行**：L2 地址约 97–98% 与 Ethereum 冻结地址重叠，57% 在 Ethereum 冻结后 1 小时内完成。

## 5. 数据说明

- `data/` **不进入 git**，随数据包提供（与 v2 交付相同的策略）；
- 本提交包含的数据子集：`recon/`（核心重建批次）、`observations/`（同窗/对齐/扩展层/实时归档）、`derived/`、`samples/`，以及看板路由需要的 `raw/exchange_labels/`（2MB）；
- **不包含** `data/raw/`（RPC 原始响应、OFAC 快照、Dune 导出、法院 PDF 缓存，约 533MB）；如需从零重建，按 `DATASET.md` §5 与各文档的复现命令执行；
- 所有研究数字锚定固定快照：SHA-256、execution ID、`generated/refreshed/data_as_of` 三段时间戳；
- **IEEE 论文（`docs/final-report-ieee*.pdf/tex`）是组内草稿，不随提交包分发**；看板「报告」链接指向的是 v2 的 `docs/final-report.html`。

## 6. 回应 feedback 的对照

| 来源 | 要求 | 对应结果 |
| --- | --- | --- |
| 中期口头 | 扩展到更多链 | TRON（10,251）+ Base/Arbitrum（1,050），同址跨链同步冻结 |
| 中期口头 | 接入交易所数据 | 9,680 条带日期标签、47.03%/15.62%、44 个冻结地址本身是交易所充值地址 |
| 中期口头 | 实时更新 | ETH+TRON 双源 finalized、120 秒、滚动归档 16,496，研究层固定 |
| 邮件 ① | 更深聚类/模式 | 图聚类 2 簇 / Lazarus 纯度 1.0；按类型冻结-解冻；金额加权批量 |
| 邮件 ② | 系统化制裁+法院匹配 | OpenSanctions 1,183 钱包；RECAP 30 docket / 50 命中 |
| 邮件 ③ | tracker 差异比较 | TronScan 固定快照双向对账 + 4-tracker 误差审计 |
| 邮件 ④ | 政策-技术建议 | 三组建议 + 三条新提案（每条挂数据） |

## 7. 已知边界（必须与结论一起读）

TRON 历史余额不可得；只统计直接转出；热钱包语义未拆分；Base 第二来源为抽样；标签只到地址级、无用户身份；
法院仅覆盖 RECAP；混币器使用 ≠ 违法；研究窗口固定（2024-01 → 2026-10），实时事件不进入研究结论。

## 8. 团队分工

- **v1 中期**：Ethereum 单链数据集（5,970 事件、67/67 审计）与中期汇报，由组员完成；
- **v2 交付（11-24）**：TRON 接入、同窗 33 个月研究、实时管线、看板框架、邮件四条初版与政策页，由组员完成；
- **v3（本次提交）**：交易所标签与定向流出、Base/Arbitrum 覆盖与复核、图聚类、多名单制裁、RECAP docket、TronScan 双向对账、按类型核心数据再分析、Dune 离线资产、看板信息架构重构；数据源注册（Etherscan / CourtListener / TronScan / Dune）

## 9. 上传到 GitHub / 给别人复现

**三个产物，各给不同的人：**

| 产物 | 大小 | 给谁 | 内容 |
| --- | ---: | --- | --- |
| `BlackList_v3_repo.zip`（= 仓库本身） | 约 6 MB | GitHub 仓库 | 仅 git 跟踪的代码/文档/看板/测试（252 文件）；`data/`、`.env` 已在 `.gitignore`；**不含 IEEE 论文草稿** |
| `BlackList_v3_data.zip` | 约 58 MB | 助教/评审（Release 附件） | 数据子集：`recon/`、`observations/`、`derived/`、`samples/`、`raw/exchange_labels`、`raw/sanctions` 钱包表、`raw/dune-exports`；解压到仓库根目录即可复现全部结果 |
| `BlackList_v3_full.zip` | 约 149 MB | 队友（写 final report） | 仓库全部内容（含 IEEE 草稿）+ **完整 `data/raw/`**（法院 PDF、OpenSanctions 原始 FTM） |

**评测说明（compile / deploy / test / 数据获取 / 实时采集需要的 API）见 README 的 [Grading Quick Start](README.md#grading-quick-start-compile--deploy--test)。**

**助教复现步骤（无需 API key）：**

```bash
git clone <repo> BlackList_v3 && cd BlackList_v3
# 从 Release 下载 BlackList_v3_data.zip，解压到当前目录（覆盖出 data/）
unzip BlackList_v3_data.zip -d .
python3 scripts/verify_delivery.py          # 7/7 PASS
python3 -m unittest discover -s tests       # 81 项通过
python3 scripts/dashboard.py --port 8778    # 8 页看板
```

**队友写 report 的步骤：** 解压 `BlackList_v3_full.zip` → 直接运行上述三条命令；全部方法、口径、数字与边界见 `docs/`（40+ 份）与 `SUBMISSION.md` 第 4 节结论清单；校验值见仓库根 `CHECKSUMS.sha256`。

**推送前清理草稿（可选）：** IEEE 草稿在本地保留但不随公开仓库提交，可用
`git rm --cached docs/final-report-ieee.tex docs/final-report-ieee.pdf docs/final-report-ieee-cn.tex docs/final-report-ieee-cn.pdf`（保留本地文件），再提交。

**绝不能提交 `.env` 或任何密钥；如曾泄露请轮换。** 需要重新采集/重跑 Dune 的部分见 [docs/reproducibility.md](docs/reproducibility.md)。

## 10. 许可

仅限课程评审与非商业学术研究复用（见 `LICENSE`）。
