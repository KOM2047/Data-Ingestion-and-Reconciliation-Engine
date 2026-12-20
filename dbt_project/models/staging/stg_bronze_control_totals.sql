-- Computes independent Bronze control totals directly from immutable raw JSONB payloads
WITH bronze_union AS (
    SELECT
        file_hash,
        'rent_roll'::text AS source_type,
        COUNT(*)::bigint AS bronze_row_count,
        COALESCE(SUM({{ parse_currency("raw_payload ->> 'amount'") }}), 0.00)::numeric(18, 2)
            AS bronze_raw_total
    FROM {{ source('bronze', 'raw_rent_roll') }}
    GROUP BY file_hash

    UNION ALL

    SELECT
        file_hash,
        'expenses'::text AS source_type,
        COUNT(*)::bigint AS bronze_row_count,
        COALESCE(SUM({{ parse_currency("raw_payload ->> 'amount'") }}), 0.00)::numeric(18, 2)
            AS bronze_raw_total
    FROM {{ source('bronze', 'raw_expenses') }}
    GROUP BY file_hash

    UNION ALL

    SELECT
        file_hash,
        'invoices'::text AS source_type,
        COUNT(*)::bigint AS bronze_row_count,
        COALESCE(SUM({{ parse_currency("raw_payload ->> 'line_amount'") }}), 0.00)::numeric(18, 2)
            AS bronze_raw_total
    FROM {{ source('bronze', 'raw_invoices') }}
    GROUP BY file_hash

    UNION ALL

    SELECT
        file_hash,
        'lease_schedules'::text AS source_type,
        COUNT(*)::bigint AS bronze_row_count,
        COALESCE(
            SUM({{ parse_currency("raw_payload ->> 'monthly_base_rent'") }}),
            0.00
        )::numeric(18, 2) AS bronze_raw_total
    FROM {{ source('bronze', 'raw_lease_schedules') }}
    GROUP BY file_hash
)

SELECT
    file_hash,
    source_type,
    bronze_row_count,
    bronze_raw_total
FROM bronze_union
