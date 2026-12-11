-- F1 | Delivery DataMart | fact_deliverable_progress_monthly
-- Grain: one deliverable per reporting month (periodic snapshot, monthly SCD slice).
-- Incremental: each pipeline run writes only the processing month's slice;
-- re-running the same month replaces its rows (delete+insert) -> idempotent.
{{ config(
    materialized='incremental',
    unique_key='deliverable_month_key',
    incremental_strategy='delete+insert'
) }}

with pm as (
    select month_start, month_end
    from {{ ref('dim_month') }}
    where month_start = cast('{{ var("processing_month") }}' || '-01' as date)
),
cur_deliverable as (
    select *
    from {{ ref('stg_deliverable') }}
    where extract_month = '{{ var("processing_month") }}'
),
hours_asof as (
    -- cumulative and in-month actual hours from the current cumulative slice
    select
        deliverable_id,
        sum(actual_hours) as cumulative_actual_hours,
        sum(case when work_month_start = (select month_start from pm) then actual_hours else 0 end) as actual_hours_in_month
    from {{ ref('stg_consultant_deliverable_hours') }}
    where extract_month = '{{ var("processing_month") }}'
    group by deliverable_id
)
select
    cast(cast(d.deliverable_id as varchar) || '-' || cast(m.month_key as varchar) as varchar) as deliverable_month_key,
    d.deliverable_id,
    m.month_key                                        as reporting_month_key,
    -- temporal join: dimension versions effective at reporting month-end
    dd.deliverable_sk,
    dp.project_sk,
    d.project_id,
    dd.deliverable_status                              as status_as_of_month_end,
    d.planned_hours,
    d.pct_complete                                     as pct_complete_as_of_month_end,
    d.actual_start_date,
    d.actual_end_date,
    coalesce(h.cumulative_actual_hours, 0)             as cumulative_actual_hours,
    coalesce(h.actual_hours_in_month, 0)               as actual_hours_in_month,
    d.planned_hours * (1 - d.pct_complete)             as estimated_hours_remaining,
    case when d.due_date < m.month_end and d.pct_complete < 1.0 then 1 else 0 end as is_overdue
from cur_deliverable d
cross join pm
join {{ ref('dim_month') }} m on m.month_start = pm.month_start
left join hours_asof h on h.deliverable_id = d.deliverable_id
left join {{ ref('dim_deliverable') }} dd
    on dd.deliverable_id = d.deliverable_id
   and pm.month_end >= dd.effective_from
   and (dd.effective_to is null or pm.month_end < dd.effective_to)
left join {{ ref('dim_project') }} dp
    on dp.project_id = d.project_id
   and pm.month_end >= dp.effective_from
   and (dp.effective_to is null or pm.month_end < dp.effective_to)
