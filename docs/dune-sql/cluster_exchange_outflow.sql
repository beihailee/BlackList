WITH entries AS (
  SELECT * FROM (VALUES
    (0x5227f603c1ee34ce3c06efe6477003bdfccb2f8c, TIMESTAMP '2026-10-29 21:01:35', 'USDT'),(0x9749292d74fd460982d0912ea9515ea24736c762, TIMESTAMP '2026-10-29 21:01:35', 'USDT'),(0x0ddf0480016e6bcb2c1f5d190d221fba1320697e, TIMESTAMP '2026-10-29 21:01:47', 'USDT'),(0x8d53903625b8e839b9df4bd28b0efb1cd6b8639a, TIMESTAMP '2026-10-29 21:02:47', 'USDT'),(0x5227f603c1ee34ce3c06efe6477003bdfccb2f8c, TIMESTAMP '2026-10-29 21:04:59', 'USDC'),(0x7aa4d3029e4c6a8e916300014ad95b6d6c03bfd1, TIMESTAMP '2026-10-29 21:12:35', 'USDT'),(0xaa246bf639586a6ba46762d378ce50ca4fc654a0, TIMESTAMP '2026-10-29 21:14:59', 'USDT'),(0xccbef95633adb5cd2b5038db5a38d77e726ca263, TIMESTAMP '2026-10-29 21:16:47', 'USDT'),(0xb171ca86f82070282138352ff7111b494060c8c3, TIMESTAMP '2026-10-29 21:18:59', 'USDT'),(0x28c6c06298d514db089934071355e5743bf21d60, TIMESTAMP '2026-10-29 22:06:23', 'USDT'),(0xc39e690bea48448cc47e7acddfe30e6453e09824, TIMESTAMP '2026-10-29 23:31:59', 'USDC'),(0x28c6c06298d514db089934071355e5743bf21d60, TIMESTAMP '2026-10-29 23:53:35', 'USDC'),(0xee7ae85f2fe2239e27d9c1e23fffe168d63b4055, TIMESTAMP '2026-10-29 23:54:59', 'USDC')
  ) AS t(address, freeze_time, token)
),
xfer AS (
  SELECT e.address AS subject, e.token, e.freeze_time, t.block_time, t."to" AS counterparty, t.amount_raw
  FROM entries e
  JOIN tokens.transfers t
    ON t.blockchain = 'ethereum'
   AND t."from" = e.address
   AND t.contract_address = CASE e.token WHEN 'USDT' THEN 0xdac17f958d2ee523a2206206994597c13d831ec7 ELSE 0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48 END
   AND t.block_time >= e.freeze_time - INTERVAL '7' DAY
   AND t.block_time < e.freeze_time
   AND t.block_month >= DATE '2026-09-01'
),
labels AS (
  SELECT address, min(cex_name) AS cex_name, min(label_time) AS label_time, min(label_type) AS label_type
  FROM (
    SELECT address, cex_name, consolidation_first_block_time AS label_time, 'deposit' AS label_type
    FROM cex.deposit_addresses WHERE blockchain='ethereum'
    UNION ALL
    SELECT address, cex_name, CAST(added_date AS TIMESTAMP), 'hot'
    FROM cex.addresses WHERE blockchain='ethereum'
  ) l GROUP BY address
)
SELECT e.address, e.token, e.freeze_time,
  sum(CASE WHEN x.block_time >= e.freeze_time - INTERVAL '1' DAY THEN x.amount_raw ELSE 0 END) AS gross_1d_raw,
  sum(x.amount_raw) AS gross_7d_raw,
  sum(CASE WHEN x.block_time >= e.freeze_time - INTERVAL '1' DAY AND lb.address IS NOT NULL THEN x.amount_raw ELSE 0 END) AS labeled_1d_raw,
  sum(CASE WHEN lb.address IS NOT NULL THEN x.amount_raw ELSE 0 END) AS labeled_7d_raw,
  count(x.counterparty) AS transfer_count
FROM entries e
LEFT JOIN xfer x ON x.subject=e.address AND x.freeze_time=e.freeze_time
LEFT JOIN labels lb ON lb.address=x.counterparty AND lb.label_time < e.freeze_time
GROUP BY e.address, e.token, e.freeze_time
ORDER BY e.freeze_time