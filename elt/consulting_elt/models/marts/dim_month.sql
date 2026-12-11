-- dim_month: monthly calendar (Type 1 reference), shared by all monthly facts
select
    cast(cast(extract(year from month_start) as varchar) || lpad(cast(extract(month from month_start) as varchar), 2, '0') as integer) as month_key,
    month_start,
    cast(last_day(month_start) as date) as month_end,
    cast(extract(year from month_start) as integer)    as year_number,
    cast(extract(quarter from month_start) as integer) as quarter_number,
    cast(extract(month from month_start) as integer)   as month_number
from (
    select distinct date_trunc('month', full_date) as month_start
    from {{ ref('dim_date') }}
)
