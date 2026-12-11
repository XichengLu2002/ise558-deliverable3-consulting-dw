-- Staging: deliverable (= task; snapshot input for SCD processing; Type 2 tracked: status)
select
    cast(extract_month as varchar)      as extract_month,
    cast(extract_date as date)          as extract_date,
    cast(date_trunc('month', cast(extract_date as date)) as date) as effective_date,
    cast(deliverable_id as integer)     as deliverable_id,
    cast(project_id as integer)         as project_id,
    trim(name)                          as deliverable_name,
    cast(seq as integer)                as seq,
    cast(substr(planned_start_date, 1, 10) as date)  as planned_start_date,
    cast(substr(due_date, 1, 10) as date)           as due_date,
    cast(planned_hours as double)       as planned_hours,
    cast(case when actual_start_date is null then null else substr(actual_start_date, 1, 10) end as date) as actual_start_date,
    cast(case when actual_end_date is null then null else substr(actual_end_date, 1, 10) end as date)   as actual_end_date,
    trim(status)                        as deliverable_status,
    cast(pct_complete as double)        as pct_complete
from {{ source('raw_sources', 'deliverable') }}
