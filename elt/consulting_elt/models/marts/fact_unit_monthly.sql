-- F6 | Finance DataMart | fact_unit_monthly
-- Grain: one business unit per snapshot month, cumulative year-to-date measures
-- (modified from the Deliverable 2 unit monthly P&L: the operational source
-- has no revenue-credit or payroll-allocation ledger).
-- Attribution rules:
--   * Revenue and project expense -> the OWNING unit of the project.
--   * Labor cost -> the consultant's HOME unit at the work month (temporal
--     join against the SCD Type 2 consultant dimension).
{{ config(
    materialized='incremental',
    unique_key='unit_month_key',
    incremental_strategy='delete+insert'
) }}

with pm as (
    select month_start, month_end
    from {{ ref('dim_month') }}
    where month_start = cast('{{ var("processing_month") }}' || '-01' as date)
),
cur_project as (
    select project_id, business_unit_id, contract_type
    from {{ ref('stg_project') }}
    where extract_month = '{{ var("processing_month") }}'
),
hours_costed as (
    select
        d.project_id,
        dc.business_unit_id            as consultant_home_unit_at_work,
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
    join cur_project p on p.project_id = d.project_id
    left join {{ ref('dim_consultant') }} dc
        on dc.consultant_id = h.consultant_id
       and h.work_month_start >= dc.effective_from
       and (dc.effective_to is null or h.work_month_start < dc.effective_to)
    left join {{ ref('stg_billing_rate') }} br
        on br.project_id = d.project_id
       and br.title_id = dc.current_title_id
       and br.extract_month = '{{ var("processing_month") }}'
    where h.extract_month = '{{ var("processing_month") }}'
),
labor_by_home_unit as (
    select consultant_home_unit_at_work as business_unit_id,
           sum(actual_hours) as labor_hours_to_date,
           sum(labor_cost)   as labor_cost_to_date
    from hours_costed
    group by 1
),
revenue_by_owning_unit as (
    select p.business_unit_id,
           sum(hc.tm_revenue) as tm_revenue_to_date
    from hours_costed hc
    join cur_project p on p.project_id = hc.project_id
    group by 1
),
fp_by_unit as (
    select f.business_unit_id, sum(fp_amount) as fp_revenue_to_date
    from (
        select
            p.business_unit_id,
            p2.fixed_price_amount * (
                case when tot.total_planned = 0 then 0
                     else tot.earned_planned / tot.total_planned end
            ) as fp_amount
        from cur_project p
        join {{ ref('stg_project') }} p2 on p2.project_id = p.project_id
           and p2.extract_month = '{{ var("processing_month") }}'
        join (
            select project_id,
                   sum(planned_hours) as total_planned,
                   sum(planned_hours * pct_complete) as earned_planned
            from {{ ref('stg_deliverable') }}
            where extract_month = '{{ var("processing_month") }}'
            group by project_id
        ) tot on tot.project_id = p.project_id
        where p.contract_type = 'FIXED_PRICE'
    ) f
    group by f.business_unit_id
),
expense_by_owning_unit as (
    select p.business_unit_id, sum(e.amount) as expense_to_date
    from {{ ref('stg_expense') }} e
    join cur_project p on p.project_id = e.project_id
    where e.extract_month = '{{ var("processing_month") }}'
      and e.expense_date <= (select month_end from pm)
    group by 1
),
units as (
    select business_unit_id from {{ ref('dim_business_unit') }}
)
select
    cast(cast(u.business_unit_id as varchar) || '-' || cast(m.month_key as varchar) as varchar) as unit_month_key,
    u.business_unit_id,
    m.month_key                                        as snapshot_month_key,
    coalesce(r.tm_revenue_to_date, 0)                  as tm_revenue_to_date,
    coalesce(f.fp_revenue_to_date, 0)                  as fp_revenue_to_date,
    coalesce(r.tm_revenue_to_date, 0) + coalesce(f.fp_revenue_to_date, 0) as revenue_to_date,
    coalesce(l.labor_hours_to_date, 0)                 as labor_hours_to_date,
    coalesce(l.labor_cost_to_date, 0)                  as labor_cost_to_date,
    coalesce(x.expense_to_date, 0)                     as expense_to_date,
    coalesce(r.tm_revenue_to_date, 0) + coalesce(f.fp_revenue_to_date, 0)
      - coalesce(l.labor_cost_to_date, 0)
      - coalesce(x.expense_to_date, 0)                 as gross_margin_to_date
from units u
cross join pm
join {{ ref('dim_month') }} m on m.month_start = pm.month_start
left join labor_by_home_unit l on l.business_unit_id = u.business_unit_id
left join revenue_by_owning_unit r on r.business_unit_id = u.business_unit_id
left join fp_by_unit f on f.business_unit_id = u.business_unit_id
left join expense_by_owning_unit x on x.business_unit_id = u.business_unit_id
