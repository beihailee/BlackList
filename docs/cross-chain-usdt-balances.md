# 同时点 USDT 余额抽样

比较的是 Ethereum 和 TRON 上 USDT 合约仍列入黑名单的**已核验样本**。从项目 2026 年 11 月 13 日固定研究末尾的日志出发，用两链相同的规则选择地址。保留最后一次可判定的状态变更为加黑的地址，按最后加黑区块从近到远取各 8 个。同一区块的地址按规范化地址排序。若 TRON 同一地址的末区块包含不同交易中的相反变更，则跳过该地址，因为原表的日志位置是交易内部位置。销毁事件与移除加黑是不同的动作。

## 同一时间如何核验

- 共享时间取两家 Ethereum RPC 都已最终确认的区块时间。Ethereum 的 `getBlackListStatus` 和 `balanceOf` 在该明确区块分别向两家来源查询。
- TRON 找到共享时间前最后一个区块及其下一块。TronGrid 的合约调用提供最新状态。读数由两个已固化链头夹住。从 TRON 对照区块之后直到读取后的固化链头，检查选中地址是否有 USDT 转入或转出、加黑、移除或销毁事件，并检查合约级发行、赎回和迁移。区间内发生相关变化的地址不进入余额汇总。用已知存在的转账和加黑日志验证过滤器可检出命中记录。
- 每条链保留区块高度、哈希、时间和数据源。TRON 状态读取和日志来自同一供应商。这一抽样不推断两链全体地址的余额。先前 Ethereum 余额集中度使用自己的历史截止块，保留其既有样本口径。

[TRON eth_call 官方说明](https://developers.tron.network/reference/eth_call) · [TRON eth_getLogs 官方说明](https://developers.tron.network/reference/eth_getlogs)

## 本次结果

共享时点为 2026-11-21 09:13:59 UTC。Ethereum 使用区块 26,462,510，TRON 使用区块 88,192,774。两链各取 8 个地址，均通过核验并有正余额。

| 链 | 样本数 | USDT 样本余额合计 |
| --- | ---: | ---: |
| Ethereum | 8 | 2,217,006.733962 |
| TRON | 8 | 2,877,758.465592 |

## 本机输出

- `data/observations/review/usdt_cross_chain_balances.csv` 的余额以最小单位记录，USDT 为六位小数。
- `data/observations/review/usdt_cross_chain_balances.json` 保存页面使用的两链统计。
- `data/observations/review/usdt_cross_chain_balance_evidence.json` 保存地址、区块和 TRON 日志范围及过滤器核对结果。

联网执行 `python3 scripts/build_cross_chain_balances.py --output /path/to/new-sample` 可生成一个新的测量时点。应保存当次输出作为证据。
