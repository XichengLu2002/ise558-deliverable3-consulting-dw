-- Staging: consultant_title_history (salary by title period; no mid-year changes in source)
select
    cast(extract_month as varchar)      as extract_month,
    cast(consultant_id as integer)      as consultant_id,
    cast(title_id as integer)           as title_id,
    cast(salary as double)              as annual_salary,
    cast(substr(start_date, 1, 10) as date) as title_start_date,
    cast(case when end_date is null then null else substr(end_date, 1, 10) end as date) as title_end_date
from {{ source('raw_sources', 'consultant_title_history') }}
