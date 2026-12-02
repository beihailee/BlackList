-- 跨链桥地址标签（Ethereum / Base / Arbitrum 三链）
SELECT 'ethereum' AS blockchain, lower(address) AS address, bridge_name, description FROM addresses_ethereum.bridges
UNION ALL
SELECT 'base', lower(address), bridge_name, description FROM addresses_base.bridges
UNION ALL
SELECT 'arbitrum', lower(address), bridge_name, description FROM addresses_arbitrum.bridges
ORDER BY blockchain, bridge_name
