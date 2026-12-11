-- SCD integrity: exactly one dimension row per consultant may be current.
select consultant_id, sum(is_current) as current_rows
from {{ ref('dim_consultant') }}
group by consultant_id
having sum(is_current) <> 1
