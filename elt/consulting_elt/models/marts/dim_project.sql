-- dim_project: SCD Type 2 on project_status; Type 1 broadcast of descriptive
-- attributes (immutable in source: planned dates/hours, budget, contract type).
with snapshot_rows as (
    select * from {{ ref('snap_project') }}
),
latest_attributes as (
    -- SCD Type 1 truth from the freshest monthly slice
    select distinct project_id, client_id, business_unit_id, project_name, contract_type,
           planned_start_date, planned_end_date, fixed_price_amount,
           estimated_budget, planned_hours
    from {{ ref('stg_project') }}
    where extract_month = '{{ var("processing_month") }}'
)
select
    cast(s.dbt_scd_id as varchar)      as project_sk,
    cast(s.project_id as integer)      as project_id,
    a.client_id,
    a.business_unit_id,
    a.project_name,
    a.contract_type,
    s.project_status,
    a.planned_start_date,
    a.planned_end_date,
    a.fixed_price_amount,
    a.estimated_budget,
    a.planned_hours,
    cast(s.dbt_valid_from as date)     as effective_from,
    cast(s.dbt_valid_to as date)       as effective_to,
    case when s.dbt_valid_to is null then 1 else 0 end as is_current
from snapshot_rows s
left join latest_attributes a on a.project_id = s.project_id
