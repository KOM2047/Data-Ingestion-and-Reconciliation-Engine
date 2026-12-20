WITH lease_tenants AS (
    SELECT
        tenant_id,
        tenant_name,
        property_id,
        unit_number,
        lease_start_date,
        lease_end_date,
        monthly_base_rent,
        escalation_rate,
        file_hash,
        lineage_id
    FROM {{ source('silver', 'stg_lease_schedules') }}
),

rent_roll_only_tenants AS (
    SELECT DISTINCT
        r.tenant_id,
        r.tenant_name,
        r.property_id,
        r.unit_number,
        NULL::date AS lease_start_date,
        NULL::date AS lease_end_date,
        NULL::numeric(18, 2) AS monthly_base_rent,
        NULL::numeric(6, 4) AS escalation_rate,
        NULL::char(64) AS file_hash,
        NULL::uuid AS lineage_id
    FROM {{ source('silver', 'stg_rent_roll') }} r
    LEFT JOIN lease_tenants l ON l.tenant_id = r.tenant_id
    WHERE l.tenant_id IS NULL
),

combined AS (
    SELECT * FROM lease_tenants
    UNION ALL
    SELECT * FROM rent_roll_only_tenants
)

SELECT
    md5(tenant_id) AS tenant_key,
    tenant_id,
    tenant_name,
    property_id,
    unit_number,
    lease_start_date,
    lease_end_date,
    monthly_base_rent,
    escalation_rate,
    file_hash,
    lineage_id
FROM combined
