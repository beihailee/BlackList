-- Tornado Cash 全量存取记录（Ethereum），供 trial 到期后离线做任意地址匹配
SELECT 'eth_deposit' AS kind, evt_tx_hash AS tx_hash, evt_block_time AS block_time,
       evt_tx_from AS actor, CAST(NULL AS VARBINARY) AS recipient, contract_address AS pool
FROM tornado_cash_ethereum.eth_evt_deposit
UNION ALL
SELECT 'erc20_deposit', evt_tx_hash, evt_block_time, evt_tx_from, CAST(NULL AS VARBINARY), contract_address
FROM tornado_cash_ethereum.erc20_evt_deposit
UNION ALL
SELECT 'eth_withdrawal', evt_tx_hash, evt_block_time, evt_tx_from, "to", contract_address
FROM tornado_cash_ethereum.eth_evt_withdrawal
UNION ALL
SELECT 'erc20_withdrawal', evt_tx_hash, evt_block_time, evt_tx_from, "to", contract_address
FROM tornado_cash_ethereum.erc20_evt_withdrawal
ORDER BY block_time
