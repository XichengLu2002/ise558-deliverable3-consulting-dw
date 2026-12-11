-- F2 | Delivery DataMart | fact_expense
-- Grain: one project expense transaction (modified from the Deliverable 2
-- "expense forecast" fact: the operational source contains actual expenses
-- only, with no forecast submissions).
-- Incremental: append-only natural key; rerunning a month inserts nothing new.
{{ config(
    materialized='incremental',
    unique_key='expense_id',
    incremental_strategy='delete+insert'
) }}

with pm as (
    select month_start, month_end
    from {{ ref('dim_month') }}
    where month_start = cast('{{ var("processing_month") }}' || '-01' as date)
)
select
    e.expense_id,
    cast(cast(extract(year from e.expense_date) as varchar) || lpad(cast(extract(month from e.expense_date) as varchar), 2, '0') as integer) as expense_month_key,
    dtd.date_key                                      as expense_date_key,
    e.project_id,
    e.deliverable_id,
    dp.project_sk,
    dd.deliverable_sk,
    e.expense_date,
    e.amount
from {{ ref('stg_expense') }} e
cross join pm
join {{ ref('dim_date') }} dtd on dtd.full_date = e.expense_date
left join {{ ref('dim_project') }} dp
    on dp.project_id = e.project_id
   and e.expense_date >= dp.effective_from
   and (dp.effective_to is null or e.expense_date < dp.effective_to)
left join {{ ref('dim_deliverable') }} dd
    on dd.deliverable_id = e.deliverable_id
   and e.expense_date >= dd.effective_from
   and (dd.effective_to is null or e.expense_date < dd.effective_to)
where e.extract_month = '{{ var("processing_month") }}'
  {% if is_incremental() %}
  and not exists (
      select 1 from {{ this }} t where t.expense_id = e.expense_id
  )
  {% endif %}
