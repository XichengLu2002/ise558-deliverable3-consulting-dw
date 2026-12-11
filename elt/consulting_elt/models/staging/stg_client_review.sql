-- Staging: client_review (deliverable acceptance events; append-only)
select
    cast(extract_month as varchar)      as extract_month,
    cast(review_id as integer)          as review_id,
    cast(deliverable_id as integer)     as deliverable_id,
    cast(substr(review_date, 1, 10) as date) as review_date,
    trim(outcome)                       as outcome
from {{ source('raw_sources', 'client_review') }}
