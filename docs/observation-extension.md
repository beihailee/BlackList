# Ethereum 增量监测、Tron USDT 与交易所标签试点

本扩展从 GitHub 提交 `3a59a20` 派生。输出位于 `data/observations/`，可以与固定研究快照一起使用。研究窗口、核心表契约和原有审计保持原来的口径。正式交付流程见 [本机交付指南](delivery.md)。

## 1. Ethereum 双源增量监测

从目录根运行 Python 3.10+。扩展脚本用 Python 标准库提供 HTTPS 请求、SQLite 断点和 CSV/JSON 导出。

```bash
# 补扫已达最终性的区块，做一次核对并退出
python3 scripts/monitor_ethereum.py

# 补扫后，每 120 秒复查，运行 72 小时
python3 scripts/monitor_ethereum.py --interval 120 --duration-hours 72
```

- 默认从 **26,404,631** 开始，使用 Tenderly 和 MEV Blocker 两个公开端点。可用环境变量 `ETH_MONITOR_RPC` 和 `ETH_MONITOR_REFERENCE_RPC` 更换端点（两者必须是不同供应商）；`ETH_MONITOR_CHUNK` 控制 `eth_getLogs` 区间，默认 2000。端点应来自不同供应商，端点的底层节点拓扑未纳入核验。
- 每轮获取两个端点都达到最终性的高度，对照每段末块哈希，以及交易哈希、日志序号、合约、topic 和原始 data。一致后写入事件并原子推进断点，有差异则保存双方数据，重试同一段。相同输出目录会继续既有断点。
- `events.csv` 提供最终性验证后的事件。第一轮归为补扫，后续轮询归为增量。延迟从区块时间算到**首次双源核对成功**，仅统计增量数据，包含最终性等待时间。两来源均为空的已核对区间仍计入 `checks.csv`。运行状态、积累的差异和延迟中位数见 `summary.json`。
- 默认块段 2,000（`ETH_MONITOR_CHUNK` 或 `--chunk` 可调）。免费公共端点的 `eth_getLogs` 区间上限差异很大（实测：Tenderly 2000+、publicnode 近期 2000 但更早区块要求归档 token、drpc 仅 100），所以要两端都覆盖的最小值——用 drpc 作参照时设 `ETH_MONITOR_CHUNK=100`。提供商未返回完整范围或报错时，保持断点并报告错误。Mac 上如果 Python 没有配置可信 CA，可使用已有证书的 Python 环境。
- 只运行一个定时进程来更新同一套导出目录。停机后再次运行同一命令即可补齐停机期间数据。定时运行需要机器保持开启并可访问外网。

[Python 所使用的 Ethereum JSON-RPC 方法](https://ethereum.org/developers/docs/apis/json-rpc/)

## 2. Tron USDT 历史事件与同期比较

```bash
python3 scripts/backfill_tron_usdt.py
python3 scripts/compare_observed_events.py --fetch-ethereum --fetch-tron-bounds
```

对 USDT 合约按固定的 UTC 时间段取已确认的加黑、移除日志，用交易 ID 与日志索引去重，SQLite 事务留存窗口检查点。配置 `TRONGRID_API_KEY` 可使用持有密钥的限额，默认也允许尝试公开接口。若遇服务限额可用相同命令续跑。

默认覆盖与论文 Ethereum 样本相同的 UTC 窗口 **[2020-06-16 04:39:08, 2026-11-13 07:44:48)**。采集完成后按加黑和移除各取分散于观察期的样本，以 solidified 交易回执检查区块、合约、topic、日志索引和地址。事件索引和回执读取都在 TronGrid 服务下，样本核验结果不等于全量独立端点检索的覆盖率。使用 `--fetch-tron-bounds` 时额外记录括住时间窗口的相邻区块头和哈希。

`usdt_chain_comparison.csv` 报告两条链的日志数及有加黑日志的去重地址数。它采用链上日志口径，包含可能未改变状态的重复日志。Tron 余额、销毁和跨链实体归并在此比较范围之外。Ethereum 的历史输入来自 Tenderly，事件行数与原研究清单校验。采集/核验口径可在相应 JSON 中追溯。

[TronGrid 事件查询接口](https://developers.tron.network/reference/get-events-by-contract-address) · [TRON 日志与回执](https://developers.tron.network/docs/event)

## 3. 交易所历史标签试点

```bash
python3 scripts/check_exchange_wallets.py --events data/observations/ethereum-study/ethereum-logs.json
```

`config/exchange_wallet_pilot.csv` 包含 Crypto.com（4 个）和 KuCoin（9 个）在 **2022-11-11** 官方公布的 Ethereum 钱包。记录地址、平台、公开日期、日期依据、钱包类型和原文来源。公开日期为日粒度，所以仅在早于事件 UTC 日期时用于历史比较。公开钱包标签和事件地址重合仅说明该地址出现在历史披露中，官方储备钱包样本不能用来推算用户交易所充值或全部资金流向。若未来引入带日期的充值地址及经核验的转账快照，再运行独立的资金流向分析。

输入也可为项目原有 `events.csv` 或增量导出的 Ethereum `events.csv`。针对没有区块时间的历史日志 JSON，未匹配行保留日期为空。如有地址候选，先补该区块时间后再按日期核对。输出 `wallet_matches.csv` 和 `summary.json`。汇总标明输入和标签的 SHA-256，以及证据范围。

[Crypto.com 官方钱包披露](https://crypto.com/eea/company-news/transparency-first) · [KuCoin 官方钱包披露](https://www.kucoin.com/blog/transparency-and-trust-a-detailed-list-of-kucoin-s-wallets)

## 4. 离线回归检查

```bash
python3 -m unittest discover -s tests -v
```

覆盖双源不一致后重试及断点推进、Tron 分页和去重、交易所标签同日与历史匹配规则。
