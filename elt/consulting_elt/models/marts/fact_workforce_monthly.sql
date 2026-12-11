-- F4 | HR DataMart | fact_workforce_monthly
-- Grain: one employed consultant per reporting month (periodic snapshot;
-- modified from the Deliverable 2 daily grain: the operational source exposes
-- no daily attendance, termination or hire events).
-- Capacity assumption (from Deliverable 2): 8 available hours on a working
-- day (Mon-Fri), 0 on weekends; no holiday calendar is provided in source.
{{ config(
    materialized='incremental',
    unique_key='consultant_month_key',
    incremental_strategy='delete+insert'
) }}

with pm as (
    select month_start, month_end
    from {{ ref('dim_month') }}
    where month_start = cast('{{ var("processing_month") }}' || '-01' as date)
),
consultants_asof as (
    select distinct consultant_id
    from {{ ref('stg_consultant') }}
    where extract_month = '{{ var("processing_month") }}'
),
capacity as (
    select count(*) as working_days
    from {{ ref('dim_date') }} d
    join pm on d.full_date >= pm.month_start and d.full_date <= pm.month_end
    where d.is_weekend = 0
),
worked as (
    select consultant_id, sum(actual_hours) as worked_hours_in_month
    from {{ ref('stg_consultant_deliverable_hours') }}
    where extract_month = '{{ var("processing_month") }}'
      and work_month_start = (select month_start from pm)
    group by consultant_id
)
select
    cast(cast(c.consultant_id as varchar) || '-' || cast(m.month_key as varchar) as varchar) as consultant_month_key,
    c.consultant_id,
    m.month_key                                        as reporting_month_key,
    -- temporal join: consultant version effective at month-end
    dc.consultant_sk,
    dc.business_unit_id                                as business_unit_id_as_of_month_end,
    dc.current_title_id,
    dc.annual_salary,
    1                                                  as headcount_flag,
    cap.working_days * 8.0                             as available_hours,
    coalesce(w.worked_hours_in_month, 0)               as worked_hours_in_month,
    case when cap.working_days * 8.0 = 0 then null
         else coalesce(w.worked_hours_in_month, 0) / (cap.working_days * 8.0) end as utilization
from consultants_asof c
cross join pm
cross join capacity cap
join {{ ref('dim_month') }} m on m.month_start = pm.month_start
join {{ ref('dim_consultant') }} dc
    on dc.consultant_id = c.consultant_id
   and pm.month_end >= dc.effective_from
   and (dc.effective_to is null or pm.month_end < dc.effective_to)
left join worked w on w.consultant_id = c.consultant_id
