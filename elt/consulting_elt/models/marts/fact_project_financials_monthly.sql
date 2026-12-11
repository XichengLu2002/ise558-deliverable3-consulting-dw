-- F5 | Finance DataMart | fact_project_financials_monthly
-- Grain: one project per snapshot month (periodic snapshot).
-- Revenue / cost model (documented business rules, aligned with the
-- operational source):
--   * TIME_AND_MATERIALS revenue  = actual hours x billing_rate(project, title)
--     of the consultant at the work month.
--   * FIXED_PRICE revenue         = fixed_price_amount x planned-hours-weighted
--     completion of the project's deliverables (percent-complete method).
--   * Labor cost                  = actual hours x annual salary / 2080 h.
--   * Expense                     = actual project expenses to date.
{{ config(
    materialized='incremental',
    unique_key='project_month_key',
    incremental_strategy='delete+insert'
) }}

with pm as (
    select month_start, month_end
    from {{ ref('dim_month') }}
    where month_start = cast('{{ var("processing_month") }}' || '-01' as date)
),
cur_project as (
    select *
    from {{ ref('stg_project') }}
    where extract_month = '{{ var("processing_month") }}'
),
hours_revenue as (
    -- one row per consultant x deliverable x work month, costed and valued
    select
        d.project_id,
        h.actual_hours,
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
    left join {{ ref('dim_project') }} p
        on p.project_id = d.project_id
       and p.is_current = 1
    left join {{ ref('stg_billing_rate') }} br
        on br.project_id = d.project_id
       and br.title_id = dc.current_title_id
       and br.extract_month = '{{ var("processing_month") }}'
    where h.extract_month = '{{ var("processing_month") }}'
),
hr_agg as (
    select
        project_id,
        sum(actual_hours) as labor_hours_to_date,
        sum(labor_cost)   as labor_cost_to_date,
        sum(tm_revenue)   as tm_revenue_to_date
    from hours_revenue
    group by project_id
),
fp_completion as (
    -- planned-hours-weighted completion per project, as of this snapshot
    select
        project_id,
        case when sum(planned_hours) = 0 then 0
             else sum(planned_hours * pct_complete) / sum(planned_hours) end as completion_pct
    from {{ ref('stg_deliverable') }}
    where extract_month = '{{ var("processing_month") }}'
    group by project_id
),
expense_agg as (
    select project_id, sum(amount) as expense_to_date
    from {{ ref('stg_expense') }}
    where extract_month = '{{ var("processing_month") }}'
      and expense_date <= (select month_end from pm)
    group by project_id
)
select
    cast(cast(p.project_id as varchar) || '-' || cast(m.month_key as varchar) as varchar) as project_month_key,
    p.project_id,
    m.month_key                                        as snapshot_month_key,
    dp.project_sk,
    p.contract_type,
    p.project_status,
    p.business_unit_id                                 as owning_business_unit_id,
    p.fixed_price_amount,
    p.estimated_budget,
    p.planned_hours,
    coalesce(fc.completion_pct, 0)                     as completion_pct,
    coalesce(hr.labor_hours_to_date, 0)                as labor_hours_to_date,
    coalesce(hr.labor_cost_to_date, 0)                 as labor_cost_to_date,
    coalesce(hr.tm_revenue_to_date, 0)                 as tm_revenue_to_date,
    case when p.contract_type = 'FIXED_PRICE'
         then p.fixed_price_amount * coalesce(fc.completion_pct, 0)
         else 0 end                                    as fp_revenue_to_date,
    coalesce(hr.tm_revenue_to_date, 0)
      + case when p.contract_type = 'FIXED_PRICE'
             then p.fixed_price_amount * coalesce(fc.completion_pct, 0)
             else 0 end                                as revenue_to_date,
    coalesce(ex.expense_to_date, 0)                    as expense_to_date,
    coalesce(hr.tm_revenue_to_date, 0)
      + case when p.contract_type = 'FIXED_PRICE'
             then p.fixed_price_amount * coalesce(fc.completion_pct, 0)
             else 0 end
      - coalesce(hr.labor_cost_to_date, 0)
      - coalesce(ex.expense_to_date, 0)                as gross_margin_to_date
from cur_project p
cross join pm
join {{ ref('dim_month') }} m on m.month_start = pm.month_start
left join hr_agg hr on hr.project_id = p.project_id
left join fp_completion fc on fc.project_id = p.project_id
left join expense_agg ex on ex.project_id = p.project_id
left join {{ ref('dim_project') }} dp
    on dp.project_id = p.project_id
   and pm.month_end >= dp.effective_from
   and (dp.effective_to is null or pm.month_end < dp.effective_to)
