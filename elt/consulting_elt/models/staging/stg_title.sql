-- Staging: title (Type 1 reference)
select
    cast(extract_month as varchar)      as extract_month,
    cast(extract_date as date)          as extract_date,
    cast(title_id as integer)           as title_id,
    trim(name)                          as title_name
from {{ source('raw_sources', 'title') }}
