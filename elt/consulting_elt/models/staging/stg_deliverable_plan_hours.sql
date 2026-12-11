-- Staging: deliverable_plan_hours (planned hours by deliverable x title)
select
    cast(extract_month as varchar)      as extract_month,
    cast(deliverable_id as integer)     as deliverable_id,
    cast(title_id as integer)           as title_id,
    cast(planned_hours as double)       as planned_hours
from {{ source('raw_sources', 'deliverable_plan_hours') }}
