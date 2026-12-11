-- Staging: project (snapshot input for SCD processing; Type 2 tracked: status)
select
    cast(extract_month as varchar)      as extract_month,
    cast(extract_date as date)          as extract_date,
    cast(date_trunc('month', cast(extract_date as date)) as date) as effective_date,
    cast(project_id as integer)         as project_id,
    cast(client_id as integer)          as client_id,
    cast(business_unit_id as integer)   as business_unit_id,
    trim(name)                          as project_name,
    trim(type)                          as contract_type,
    trim(status)                        as project_status,
    cast(substr(entered_date, 1, 10) as date)        as entered_date,
    cast(substr(planned_start_date, 1, 10) as date)  as planned_start_date,
    cast(substr(planned_end_date, 1, 10) as date)    as planned_end_date,
    cast(fixed_price_amount as double)  as fixed_price_amount,
    cast(estimated_budget as double)    as estimated_budget,
    cast(planned_hours as double)       as planned_hours,
    trim(project_size)                  as project_size
from {{ source('raw_sources', 'project') }}
