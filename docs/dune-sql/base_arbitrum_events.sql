SELECT 'base' AS chain, block_time, block_number, block_hash, tx_hash, "index" AS log_index, topic0, topic1, contract_address
FROM base.logs
WHERE block_date >= DATE '2024-01-01' AND block_date < DATE '2026-10-01'
  AND contract_address = 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913
  AND topic0 IN (0xffa4e6181777692565cf28528fc88fd1516ea86b56da075235fa575af6a4b855,
                 0x117e3210bb9aa7d9baff172026820255c6f6c30ba8999d1c2fd88e2848137c4e)
UNION ALL
SELECT 'arbitrum', block_time, block_number, block_hash, tx_hash, "index", topic0, topic1, contract_address
FROM arbitrum.logs
WHERE block_date >= DATE '2024-01-01' AND block_date < DATE '2026-10-01'
  AND contract_address = 0xaf88d065e77c8cC2239327C5EDb3A432268e5831
  AND topic0 IN (0xffa4e6181777692565cf28528fc88fd1516ea86b56da075235fa575af6a4b855,
                 0x117e3210bb9aa7d9baff172026820255c6f6c30ba8999d1c2fd88e2848137c4e)
ORDER BY chain, block_number, log_index;
