-- 跨链桥地址标签（Ethereum）：addresses_ethereum.bridges
SELECT 'ethereum' AS blockchain, lower(address) AS address, bridge_name, description
FROM addresses_ethereum.bridges
ORDER BY bridge_name, address
