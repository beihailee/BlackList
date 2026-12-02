-- 全量「有名称」的 Dune 标签（Ethereum / Base / Arbitrum）：地址 -> 项目/实体/类别
-- 用途：试用结束后，离线给任意对手方打标签（CEX/DEX/桥/托管/诈骗等）
SELECT o.blockchain,
       '0x' || lower(to_hex(o.address)) AS address_hex,
       o.owner_key,
       d.name AS label_name,
       d.primary_category,
       d.country_name
FROM labels.owner_addresses o
JOIN labels.owner_details d ON d.owner_key = o.owner_key
WHERE o.blockchain IN ('ethereum', 'base', 'arbitrum')
ORDER BY o.blockchain, d.name
