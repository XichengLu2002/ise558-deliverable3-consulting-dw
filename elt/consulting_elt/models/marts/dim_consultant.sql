-- dim_consultant: SCD Type 2 on business_unit_id, SCD Type 1 on email / names / contact.
--
-- Type 2: each snapshot version (dbt check strategy on business_unit_id) becomes
--         one dimension row with its own surrogate key and effective window.
-- Type 1: email, first_name, last_name, contact are taken from the consultant's
--         LATEST snapshot record and broadcast to ALL versions, so history is
--         never preserved for these attributes and no new version is created
--         when only they change.
with snapshot_rows as (
    select * from {{ ref('snap_consultant') }}
),
latest_attributes as (
    -- SCD Type 1 truth: the CURRENT source state, read from the freshest
    -- monthly slice. (Snapshot rows only refresh non-tracked attributes when
    -- a tracked attribute changes, so they cannot serve as Type 1 truth.)
    select distinct consultant_id, first_name, last_name, email, contact, current_title_id
    from {{ ref('stg_consultant') }}
    where extract_month = '{{ var("processing_month") }}'
),
salary as (
    select consultant_id, max(annual_salary) as annual_salary
    from {{ ref('stg_consultant_title_history') }}
    group by consultant_id
)
select
    cast(s.dbt_scd_id as varchar)      as consultant_sk,
    cast(s.consultant_id as integer)   as consultant_id,
    a.first_name,
    a.last_name,
    a.email,
    a.contact,
    cast(a.current_title_id as integer) as current_title_id,
    coalesce(sal.annual_salary, 0)     as annual_salary,
    cast(s.business_unit_id as integer) as business_unit_id,
    cast(s.dbt_valid_from as date)     as effective_from,
    cast(s.dbt_valid_to as date)       as effective_to,
    case when s.dbt_valid_to is null then 1 else 0 end as is_current
from snapshot_rows s
left join latest_attributes a on a.consultant_id = s.consultant_id
left join salary sal on sal.consultant_id = s.consultant_id
