SELECT
    md5(property_id) AS property_key,
    property_id,
    property_name,
    property_type,
    region,
    total_units::integer AS total_units
FROM {{ ref('property_master') }}
