-- Automated Bronze -> Silver Quarantine + Gold Mathematical Balance Proof
WITH gold_totals AS (
    SELECT
        file_hash,
        'FINANCIAL_FACT'::text AS reconciliation_scope,
        COUNT(*)::bigint AS gold_row_count,
        COALESCE(SUM(amount), 0.00)::numeric(18, 2) AS gold_total
    FROM {{ ref('fact_financial_transactions') }}
    GROUP BY file_hash

    UNION ALL

    SELECT
        file_hash,
        'DIMENSION_REFERENCE'::text AS reconciliation_scope,
        COUNT(*)::bigint AS gold_row_count,
        COALESCE(SUM(monthly_base_rent), 0.00)::numeric(18, 2) AS gold_total
    FROM {{ ref('dim_tenant') }}
    WHERE file_hash IS NOT NULL
    GROUP BY file_hash
),

reconciled AS (
    SELECT
        m.file_hash,
        m.source_file_name,
        m.source_type,
        COALESCE(
            g.reconciliation_scope,
            CASE
                WHEN m.source_type = 'lease_schedules' THEN 'DIMENSION_REFERENCE'
                ELSE 'FINANCIAL_FACT'
            END
        ) AS reconciliation_scope,
        COALESCE(b.bronze_row_count, 0)::bigint AS bronze_row_count,
        COALESCE(q.silver_quarantined_row_count, 0)::bigint AS silver_quarantined_row_count,
        COALESCE(g.gold_row_count, 0)::bigint AS gold_row_count,
        (
            COALESCE(b.bronze_row_count, 0)
            - (COALESCE(q.silver_quarantined_row_count, 0) + COALESCE(g.gold_row_count, 0))
        )::bigint AS row_count_variance,
        COALESCE(b.bronze_raw_total, 0.00)::numeric(18, 2) AS bronze_raw_total,
        COALESCE(q.silver_quarantined_total, 0.00)::numeric(18, 2) AS silver_quarantined_total,
        COALESCE(g.gold_total, 0.00)::numeric(18, 2) AS gold_total,
        (
            COALESCE(b.bronze_raw_total, 0.00)
            - (COALESCE(q.silver_quarantined_total, 0.00) + COALESCE(g.gold_total, 0.00))
        )::numeric(18, 2) AS amount_variance,
        m.ingested_at
    FROM {{ source('bronze', 'ingestion_manifest') }} m
    LEFT JOIN {{ ref('stg_bronze_control_totals') }} b ON b.file_hash = m.file_hash
    LEFT JOIN {{ ref('stg_quarantine_totals') }} q ON q.file_hash = m.file_hash
    LEFT JOIN gold_totals g ON g.file_hash = m.file_hash
    WHERE m.status = 'COMPLETED'
)

SELECT
    file_hash,
    source_file_name,
    source_type,
    reconciliation_scope,
    bronze_row_count,
    silver_quarantined_row_count,
    gold_row_count,
    row_count_variance,
    bronze_raw_total,
    silver_quarantined_total,
    gold_total,
    amount_variance,
    CASE
        WHEN amount_variance = 0.00 AND row_count_variance = 0 THEN 'BALANCED'
        ELSE 'VARIANCE_DETECTED'
    END AS reconciliation_status,
    ingested_at
FROM reconciled
ORDER BY source_type, source_file_name
