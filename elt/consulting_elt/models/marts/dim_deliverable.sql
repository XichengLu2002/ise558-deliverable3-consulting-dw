-- dim_deliverable: SCD Type 2 on deliverable_status; Type 1 broadcast of the
-- immutable planned attributes (name, planned dates, planned hours).
-- pct_complete is captured as-of each version but is read from the current
-- monthly slice in the fact tables, not from this dimension.
with snapshot_rows as (
    select * from {{ ref('snap_deliverable') }}
),
latest_attributes as (
    -- SCD Type 1 truth from the freshest monthly slice
    select distinct deliverable_id, project_id, deliverable_name,
           planned_start_date, due_date, planned_hours
    from {{ ref('stg_deliverable') }}
    where extract_month = '{{ var("processing_month") }}'
)
select
    cast(s.dbt_scd_id as varchar)        as deliverable_sk,
    cast(s.deliverable_id as integer)    as deliverable_id,
    a.project_id,
    a.deliverable_name,
    a.planned_start_date,
    a.due_date,
    a.planned_hours,
    s.deliverable_status,
    cast(s.pct_complete as double)       as pct_complete_at_version_start,
    cast(s.dbt_valid_from as date)       as effective_from,
    cast(s.dbt_valid_to as date)         as effective_to,
    case when s.dbt_valid_to is null then 1 else 0 end as is_current
from snapshot_rows s
left join latest_attributes a on a.deliverable_id = s.deliverable_id
