-- Staging: business_unit (Type 1 reference, cumulative monthly slices)
select
    cast(extract_month as varchar)      as extract_month,
    cast(extract_date as date)          as extract_date,
    cast(date_trunc('month', cast(extract_date as date)) as date) as effective_date,
    cast(business_unit_id as integer)   as business_unit_id,
    trim(name)                          as unit_name
from {{ source('raw_sources', 'business_unit') }}
