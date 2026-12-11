{% snapshot snap_project %}
{{
    config(
        target_schema='snapshots',
        unique_key='project_id',
        strategy='check',
        check_cols=['project_status'],
        updated_at='effective_date'
    )
}}

-- SCD Type 2 on project_status (PLANNED -> IN_PROGRESS -> COMPLETE)
select
    project_id,
    client_id,
    business_unit_id,
    project_name,
    contract_type,
    project_status,
    planned_start_date,
    planned_end_date,
    fixed_price_amount,
    estimated_budget,
    planned_hours,
    effective_date
from {{ ref('stg_project') }}
where extract_month = '{{ var("processing_month") }}'

{% endsnapshot %}
