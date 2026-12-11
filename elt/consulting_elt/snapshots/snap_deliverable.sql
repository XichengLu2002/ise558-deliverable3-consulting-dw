{% snapshot snap_deliverable %}
{{
    config(
        target_schema='snapshots',
        unique_key='deliverable_id',
        strategy='check',
        check_cols=['deliverable_status'],
        updated_at='effective_date'
    )
}}

-- SCD Type 2 on deliverable_status (Not Started -> In Progress -> Accepted / ...)
select
    deliverable_id,
    project_id,
    deliverable_name,
    planned_start_date,
    due_date,
    planned_hours,
    deliverable_status,
    pct_complete,
    effective_date
from {{ ref('stg_deliverable') }}
where extract_month = '{{ var("processing_month") }}'

{% endsnapshot %}
