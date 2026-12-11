-- Staging: expense (transaction-grain project expenses; append-only)
select
    cast(extract_month as varchar)      as extract_month,
    cast(id as integer)                 as expense_id,
    cast(project_id as integer)         as project_id,
    cast(deliverable_id as integer)     as deliverable_id,
    cast(amount as double)              as amount,
    cast(substr(source_date, 1, 10) as date) as expense_date
from {{ source('raw_sources', 'expense') }}
