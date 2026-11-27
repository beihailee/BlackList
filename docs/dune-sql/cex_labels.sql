SELECT blockchain, address, cex_name, distinct_name, added_by, added_date
FROM cex.addresses
WHERE blockchain IN ('ethereum','base','arbitrum')
ORDER BY blockchain, cex_name, address;
