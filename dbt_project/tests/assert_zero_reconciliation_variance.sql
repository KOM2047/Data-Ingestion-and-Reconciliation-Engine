-- Singular dbt test: fails dbt build if ANY ingested file has non-zero monetary or row variance.
SELECT
    file_hash,
    source_file_name,
    source_type,
    bronze_row_count,
    silver_quarantined_row_count,
    gold_row_count,
    row_count_variance,
    bronze_raw_total,
    silver_quarantined_total,
    gold_total,
    amount_variance
FROM {{ ref('mart_reconciliation_audit') }}
WHERE ABS(amount_variance) > 0.00
   OR row_count_variance != 0
