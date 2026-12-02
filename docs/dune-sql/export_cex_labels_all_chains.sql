-- 交易所地址标签（Ethereum / Base / Arbitrum 三链）
SELECT 'ethereum' AS blockchain, lower(address) AS address, cex_name, distinct_name FROM addresses_ethereum.cex
UNION ALL
SELECT 'base', lower(address), cex_name, distinct_name FROM addresses_base.cex
UNION ALL
SELECT 'arbitrum', lower(address), cex_name, distinct_name FROM addresses_arbitrum.cex
ORDER BY blockchain, cex_name
