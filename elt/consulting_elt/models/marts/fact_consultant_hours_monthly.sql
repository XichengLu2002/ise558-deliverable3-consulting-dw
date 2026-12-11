-- F3 | HR DataMart | fact_consultant_hours_monthly
-- Grain: one consultant x deliverable x work month (modified from the
-- Deliverable 2 "one time entry" grain: the operational source records hours
-- at monthly, not daily/transactional, granularity).
-- The consultant dimension key is assigned with a TEMPORAL JOIN on work month,
-- so hours are attributed to the consultant's business unit at the time the
-- work was performed (SCD Type 2 requirement).
{{ config(
    materialized='incremental',
    unique_key='consultant_deliverable_month_key',
    incremental_strategy='delete+insert'
) }}

select
    cast(cast(h.consultant_id as varchar) || '-' || cast(h.deliverable_id as varchar) || '-' || h.year_month as varchar) as consultant_deliverable_month_key,
    h.consultant_id,
    h.deliverable_id,
    h.work_month_start,
    cast(cast(extract(year from h.work_month_start) as varchar) || lpad(cast(extract(month from h.work_month_start) as varchar), 2, '0') as integer) as work_month_key,
    dc.consultant_sk,
    dc.business_unit_id                                as consultant_business_unit_at_work,
    dd.deliverable_sk,
    dp.project_sk,
    d.project_id,
    h.actual_hours,
    -- hourly labor cost and revenue basis (Finance reuse of the HR grain)
    h.actual_hours * coalesce(dc.annual_salary, 0) / 2080.0 as labor_cost,
    case
        when p.contract_type = 'TIME_AND_MATERIALS'
            then h.actual_hours * coalesce(br.billing_rate, 0)
        else 0
    end as tm_revenue
from {{ ref('stg_consultant_deliverable_hours') }} h
join {{ ref('stg_deliverable') }} d
    on d.deliverable_id = h.deliverable_id
   and d.extract_month = '{{ var("processing_month") }}'
left join {{ ref('dim_consultant') }} dc
    on dc.consultant_id = h.consultant_id
   and h.work_month_start >= dc.effective_from
   and (dc.effective_to is null or h.work_month_start < dc.effective_to)
left join {{ ref('dim_deliverable') }} dd
    on dd.deliverable_id = h.deliverable_id
   and h.work_month_start >= dd.effective_from
   and (dd.effective_to is null or h.work_month_start < dd.effective_to)
left join {{ ref('dim_project') }} dp
    on dp.project_id = d.project_id
   and h.work_month_start >= dp.effective_from
   and (dp.effective_to is null or h.work_month_start < dp.effective_to)
left join {{ ref('dim_project') }} p
    on p.project_id = d.project_id
   and p.is_current = 1
left join {{ ref('stg_billing_rate') }} br
    on br.project_id = d.project_id
   and br.title_id = dc.current_title_id
   and br.extract_month = '{{ var("processing_month") }}'
where h.extract_month = '{{ var("processing_month") }}'
  {% if is_incremental() %}
  and not exists (
      select 1 from {{ this }} t
      where t.consultant_id = h.consultant_id
        and t.deliverable_id = h.deliverable_id
        and t.work_month_start = h.work_month_start
  )
  {% endif %}
