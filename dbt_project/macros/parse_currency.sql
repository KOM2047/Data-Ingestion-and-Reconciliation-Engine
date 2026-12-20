{% macro parse_currency(raw_expr) %}
(
    CASE
        WHEN btrim(coalesce({{ raw_expr }}, '')) ~ '^\(.*\)$'
             AND regexp_replace(
                     btrim(
                         substring(
                             btrim(coalesce({{ raw_expr }}, ''))
                             FROM 2
                             FOR char_length(btrim(coalesce({{ raw_expr }}, ''))) - 2
                         )
                     ),
                     '[$€£,\s]',
                     '',
                     'g'
                 ) ~ '^[+-]?\d+(\.\d+)?$'
            THEN -abs(
                round(
                    regexp_replace(
                        btrim(
                            substring(
                                btrim(coalesce({{ raw_expr }}, ''))
                                FROM 2
                                FOR char_length(btrim(coalesce({{ raw_expr }}, ''))) - 2
                            )
                        ),
                        '[$€£,\s]',
                        '',
                        'g'
                    )::numeric,
                    2
                )
            )::numeric(18, 2)
        WHEN regexp_replace(btrim(coalesce({{ raw_expr }}, '')), '[$€£,\s]', '', 'g')
             ~ '^[+-]?\d+(\.\d+)?$'
            THEN round(
                regexp_replace(
                    btrim(coalesce({{ raw_expr }}, '')),
                    '[$€£,\s]',
                    '',
                    'g'
                )::numeric,
                2
            )::numeric(18, 2)
        ELSE 0.00::numeric(18, 2)
    END
)
{% endmacro %}
