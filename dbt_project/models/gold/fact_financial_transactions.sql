WITH rent_roll AS (
    SELECT
        md5(r.lineage_id::text) AS transaction_id,
        r.lineage_id,
        r.file_hash,
        p.property_key,
        t.tenant_key,
        to_char(r.charge_date, 'YYYYMMDD')::integer AS date_key,
        'Revenue'::text AS transaction_type,
        r.charge_category AS category,
        'pms_rent_roll'::text AS source_system,
        r.amount::numeric(18, 2) AS amount,
        r.amount::numeric(18, 2) AS signed_amount
    FROM {{ source('silver', 'stg_rent_roll') }} r
    INNER JOIN {{ ref('dim_property') }} p ON p.property_id = r.property_id
    INNER JOIN {{ ref('dim_tenant') }} t ON t.tenant_id = r.tenant_id
),

expenses AS (
    SELECT
        md5(e.lineage_id::text) AS transaction_id,
        e.lineage_id,
        e.file_hash,
        p.property_key,
        NULL::text AS tenant_key,
        to_char(e.expense_date, 'YYYYMMDD')::integer AS date_key,
        'Expense'::text AS transaction_type,
        e.category,
        'expense_tracker_xlsx'::text AS source_system,
        e.amount::numeric(18, 2) AS amount,
        (-e.amount)::numeric(18, 2) AS signed_amount
    FROM {{ source('silver', 'stg_expenses') }} e
    INNER JOIN {{ ref('dim_property') }} p ON p.property_id = e.property_id
),

invoices AS (
    SELECT
        md5(i.lineage_id::text) AS transaction_id,
        i.lineage_id,
        i.file_hash,
        p.property_key,
        NULL::text AS tenant_key,
        to_char(i.invoice_date, 'YYYYMMDD')::integer AS date_key,
        'Expense'::text AS transaction_type,
        i.category,
        'vendor_invoices_pdf'::text AS source_system,
        i.line_amount::numeric(18, 2) AS amount,
        (-i.line_amount)::numeric(18, 2) AS signed_amount
    FROM {{ source('silver', 'stg_invoices') }} i
    INNER JOIN {{ ref('dim_property') }} p ON p.property_id = i.property_id
)

SELECT * FROM rent_roll
UNION ALL
SELECT * FROM expenses
UNION ALL
SELECT * FROM invoices
