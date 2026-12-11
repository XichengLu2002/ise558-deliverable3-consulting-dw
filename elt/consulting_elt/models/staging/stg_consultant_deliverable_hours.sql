-- Staging: consultant_deliverable_hours (monthly actual hours; append-only, never restated)
select
    cast(extract_month as varchar)      as extract_month,
    cast(consultant_id as integer)      as consultant_id,
    cast(deliverable_id as integer)     as deliverable_id,
    cast(year_month as varchar)         as year_month,
    cast(year_month || '-01' as date)   as work_month_start,
    cast(actual_hours as double)        as actual_hours
from {{ source('raw_sources', 'consultant_deliverable_hours') }}
