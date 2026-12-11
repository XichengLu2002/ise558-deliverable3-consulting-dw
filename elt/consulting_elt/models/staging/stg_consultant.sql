-- Staging: consultant (snapshot input for SCD processing)
-- SCD Type 2 tracked attribute: business_unit_id
-- SCD Type 1 attribute: email (overwritten, never versioned)
select
    cast(extract_month as varchar)      as extract_month,
    cast(extract_date as date)          as extract_date,
    cast(date_trunc('month', cast(extract_date as date)) as date) as effective_date,
    cast(consultant_id as integer)      as consultant_id,
    trim(first_name)                    as first_name,
    trim(last_name)                     as last_name,
    lower(trim(email))                  as email,
    trim(contact)                       as contact,
    cast(business_unit_id as integer)   as business_unit_id,
    cast(current_title_id as integer)   as current_title_id
from {{ source('raw_sources', 'consultant') }}
