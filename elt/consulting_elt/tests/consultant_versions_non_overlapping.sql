-- SCD integrity: effective windows of a consultant's versions must not overlap
-- (a version ends exactly when the next one begins: [from, to) intervals).
with ordered as (
    select
        consultant_id,
        effective_from,
        effective_to,
        lead(effective_from) over (partition by consultant_id order by effective_from) as next_from
    from {{ ref('dim_consultant') }}
)
select *
from ordered
where next_from is not null
  and (effective_to is null or effective_to <> next_from)
