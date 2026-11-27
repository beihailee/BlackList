# 本机交付与答辩

## 启动

采集扩展和看板需要 Python 3.10 或更新版本，使用标准库。项目默认在本机回环地址 `127.0.0.1:8765` 运行，`启动审核看板.command` 默认使用 `127.0.0.1:8778` 并开启实时同步模式。

```bash
# 查看随项目交付的固定历史与同窗快照（离线模式）
python3 scripts/dashboard.py --port 8778

# 启动看板和 Ethereum / TRON 两个实时采集进程
python3 scripts/dashboard.py --live --port 8778 --open

# 只运行一轮真实同步
python3 scripts/dashboard.py --sync-once
```

打开 <http://127.0.0.1:8778>（若未指定 `--port` 则为 <http://127.0.0.1:8765>）。若 `data/observations/comparison/` 等固定快照缺失，看板仍会启动并在页面顶部提示：跨链与深度实证区块留空，扩展层（Base / Arbitrum、标签、定向流出、截止余额）与实时采集照常工作。macOS 也可以双击根目录的 `启动审核看板.command`，它会以 `--live --port 8778 --open` 实时模式启动。按 Ctrl+C 退出，重新启动时接续既有 SQLite 断点。更换端口可加 `--port 8779`。如需连续运行，保持终端进程、本机电源及网络连接。同一个项目目录运行一套采集即可。执行单轮补扫前先退出该目录的持续采集进程，以避免同时写同一份断点。

Linux 和 macOS 终端可以用 `export` 设置以下环境变量。Windows PowerShell 使用 `$env:VARIABLE_NAME = "value"`。增量脚本从进程环境读取这些变量；原有归档重建流程仍按 README 的 `.env` 加载规则运行。

| 变量 | 默认用途 |
| --- | --- |
| `ETH_MONITOR_RPC` | Ethereum 日志和区块主来源，默认 Tenderly 公共端点 |
| `ETH_MONITOR_REFERENCE_RPC` | Ethereum 第二来源，默认 MEV Blocker，需使用不同供应商 |
| `TRON_API_URL` | TRON 已确认索引、固化区块和回执，默认 TronGrid |
| `TRONGRID_API_KEY` | 可选，使用 TronGrid 分配的配额 |
| `SSL_CERT_FILE` | 可选，Python 找不到可信 CA 时可设置为经过确认的本机证书文件 |

启动后，页面分别显示每条链的最近成功时间、同步边界、增量计数和异常。轮询间隔可用 `--interval` 配置，默认等待 120 秒后再开始下一轮。链确认、索引和验证都会影响事件显示时间。首次补扫和错误恢复后的第一轮标为补扫。

## 数据与复现

| 文件或目录 | 用途 |
| --- | --- |
| `data/observations/ethereum-study/` | 固定区块窗口的 5,970 条事件及其来源摘要 |
| `data/observations/tron/` | 固定 UTC 窗口的 10,251 条日志、边界区块、12 条回执核对和摘要 |
| `config/binance_wallets_2022.csv` | 官方披露的 11 个 Ethereum 和 8 个 TRON 钱包 |
| `config/binance_case_evidence.json` | 两笔 Ethereum 事件时间的外部证据 |
| `data/observations/comparison/` | 可离线重建的统计、地址匹配和看板数据 |
| `data/observations/ethereum/` 和 `data/observations/tron-live/` | 运行时创建的独立断点、增量事件及采集状态 |

```bash
python3 scripts/verify_delivery.py
python3 scripts/build_study.py
python3 scripts/analyze_clusters_and_discrepancies.py
python3 -m unittest discover -s tests -v

# 可选，使用两个公开 Ethereum RPC 重验 Binance 案例
python3 scripts/verify_binance_case.py

# 可选，在独立目录重新采集历史数据，保留课程交付快照
scratch_dir=$(mktemp -d)
python3 scripts/backfill_tron_usdt.py --receipt-samples 12 --output "$scratch_dir/tron"
python3 scripts/compare_observed_events.py --fetch-ethereum --fetch-tron-bounds \
  --ethereum "$scratch_dir/ethereum-study" --tron "$scratch_dir/tron" --output "$scratch_dir/comparison"
```

Ethereum 历史 fetch 使用支持大区间 `eth_getLogs` 的归档端点。提供商限制区间时，可继续使用附带快照。离线检查按 `config/study_snapshot.json` 校验固定输入，再把可重建表生成到临时目录，逐文件比对。课程交付包已包含固定快照、33 个原归档派生核验文件及离线聚类/追踪器审计输入，可寄给组员或用于课程提交。原项目目录中的滚动数据和 SQLite 会随本机采集继续更新。

复现分为三层：Tier 1（完全离线）可在无网络条件下运行 `verify_delivery.py`、`build_study.py`、`analyze_clusters_and_discrepancies.py`、`expansion_overview.py` 与全部 42 项回归测试（7 项在缺少 `data/` 时跳过）；Tier 2（公共 RPC / API）可复验 Binance 案例与 TRON 增量回执；Tier 3（归档 RPC）对应从零重跑 `data/raw/` 原始缓存与 67 项原归档审计，详参 [原复现说明](reproduction.md)。

## 验证口径

- 历史 Ethereum 数量与固定清单一致；TRON 12 条样本回执核对一致，抽查与索引使用同一供应商。
- 跨链比较统一使用 USDT 加黑和移除日志的 UTC 窗口。TRON 销毁和历史余额留空。
- Binance 以同一链上的地址和较早的官方发布日期匹配。Ethereum 两条日志的交易回执、区块哈希、日志位置和时间已分别通过两个 Ethereum RPC 复核，合计 4 项一致。
- 离线测试覆盖 Ethereum 双源不一致后再试、TRON 分页与重复、空窗口和延迟收录、断点与失败后恢复、标签日期和研究输出。
- TRON 实时索引在固化链头后额外留 120 秒，并重查最近 900 秒以补晚到记录。每条新增事件的回执与位置均须核对。若索引覆盖不足，报告按本供应商已检索范围解释。
- `study.json` 绑定固定窗口和历史输入摘要。两个滚动数据目录只记录本地采集结果。

## 本机联网验收

实测首次补扫收录 Ethereum 35 条（两个 RPC 比对一致）、TRON 82 条（索引与已确认回执逐条核对）。重新启动后，两个持久化断点均继续推进。验收轮询未收录可用于计算时延的新增事件，页面保留等待增量样本的状态。[验收记录](../data/observations/comparison/delivery_validation.json)

## 答辩演示

1. 先打开看板的 USDT 跨链对照。说明 3,181 对 9,247 是加黑日志数，切换到 Ethereum 发行人对照并解释余额口径。
2. 对照同步面板与终端日志。记下两条链的边界，暂停后重新启动，核对断点延续。无新冻结时，可以用已核对范围推进展示数据采集在运转。
3. 打开 Binance 两笔交易和官方披露，说明交易所公开身份与发行人合约冻结如何相互印证。
4. 展示 CSV、摘要、12 条回执样本、[实证报告](final-report.md)和[核心数据字典](data-dictionary.md)。

新增字段中，`timestamp_ms` 是 TRON 区块时间的毫秒 UTC，`block_timestamp` 是 Ethereum 区块时间的秒 UTC，`first_observed_at` 是本地首次验收入库时刻，`observation_mode` 区分补扫与增量，`verified_through_block` 包含相应区块，`covered_end_exclusive_ms` 不包含相应时点。

英文学术报告可直接在浏览器打开 [HTML 版](final-report.html)。如编辑了 Markdown 原稿，并在本机装有 Pandoc，可更新网页版本：

```bash
pandoc docs/final-report.md --from=gfm --standalone \
  --metadata 'pagetitle=Observable Stablecoin Blacklist Events on Ethereum and TRON' \
  --metadata lang=en --css report.css --output docs/final-report.html
```
