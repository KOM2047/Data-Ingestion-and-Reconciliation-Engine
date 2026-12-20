WITH date_spine AS (
    SELECT
        generate_series('2023-01-01'::date, '2030-12-31'::date, interval '1 day')::date
            AS full_date
)

SELECT
    to_char(full_date, 'YYYYMMDD')::integer AS date_key,
    full_date,
    EXTRACT(YEAR FROM full_date)::integer AS year,
    EXTRACT(QUARTER FROM full_date)::integer AS quarter,
    EXTRACT(MONTH FROM full_date)::integer AS month,
    trim(to_char(full_date, 'Month')) AS month_name,
    trim(to_char(full_date, 'Day')) AS day_of_week
FROM date_spine
