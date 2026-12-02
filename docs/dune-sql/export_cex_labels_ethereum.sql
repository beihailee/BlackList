-- 交易所地址标签（Ethereum）：addresses_ethereum.cex
SELECT 'ethereum' AS blockchain, lower(address) AS address, cex_name, distinct_name
FROM addresses_ethereum.cex
ORDER BY cex_name, address
