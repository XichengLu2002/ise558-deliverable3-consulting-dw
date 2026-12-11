-- dim_date: static calendar 2025-01-01 .. 2026-12-31 (Type 1 reference)
-- Generated from a cross join of three small reference relations so the spine
-- works identically on DuckDB and Snowflake (no recursive CTE / GENERATOR).
with base as (
    select cast(row_number() over (order by t.title_id, b.business_unit_id, c.consultant_id) as integer) as rn
    from (select distinct title_id from {{ ref('stg_title') }} where extract_month = '{{ var("processing_month") }}') t
    cross join (select distinct business_unit_id from {{ ref('stg_business_unit') }} where extract_month = '{{ var("processing_month") }}') b
    cross join (select distinct consultant_id from {{ ref('stg_consultant') }} where extract_month = '{{ var("processing_month") }}') c
),
dates as (
    select cast(date '2025-01-01' + (rn - 1) as date) as full_date
    from base
    where rn <= 731
)
select
    cast(cast(extract(year from full_date) as varchar) || lpad(cast(extract(month from full_date) as varchar), 2, '0') || lpad(cast(extract(day from full_date) as varchar), 2, '0') as integer) as date_key,
    full_date,
    cast(extract(year from full_date) as integer)       as year_number,
    cast(extract(quarter from full_date) as integer)    as quarter_number,
    cast(extract(month from full_date) as integer)      as month_number,
    cast(extract(dow from full_date) as integer)        as day_of_week,
    case when extract(dow from full_date) in (0, 6) then 1 else 0 end as is_weekend
from dates
