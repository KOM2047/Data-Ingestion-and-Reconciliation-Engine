SELECT
    file_hash,
    COUNT(*)::bigint AS silver_quarantined_row_count,
    COALESCE(SUM(parsed_amount), 0.00)::numeric(18, 2) AS silver_quarantined_total
FROM {{ source('silver', 'quarantine_records') }}
GROUP BY file_hash
