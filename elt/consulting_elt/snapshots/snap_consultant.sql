{% snapshot snap_consultant %}
{{
    config(
        target_schema='snapshots',
        unique_key='consultant_id',
        strategy='check',
        check_cols=['business_unit_id'],
        updated_at='effective_date'
    )
}}

-- SCD Type 2 on business_unit_id; email is intentionally NOT tracked
-- (Type 1 overwrite handled downstream in dim_consultant).
-- Changes first observed in a monthly snapshot are effective on the first
-- day of that month (effective_date = DATE_TRUNC('month', extract_date)).
select
    consultant_id,
    first_name,
    last_name,
    email,
    contact,
    business_unit_id,
    current_title_id,
    effective_date
from {{ ref('stg_consultant') }}
where extract_month = '{{ var("processing_month") }}'

{% endsnapshot %}
