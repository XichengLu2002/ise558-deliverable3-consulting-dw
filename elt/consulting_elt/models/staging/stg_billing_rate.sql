-- Staging: billing_rate (hourly billing rate by project x title; never restated)
select
    cast(extract_month as varchar)      as extract_month,
    cast(project_id as integer)         as project_id,
    cast(title_id as integer)           as title_id,
    cast(rate as double)                as billing_rate
from {{ source('raw_sources', 'billing_rate') }}
