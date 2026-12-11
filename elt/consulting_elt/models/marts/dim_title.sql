-- dim_title: Type 1 reference dimension
select
    cast(title_id as integer) as title_id,
    any_value(title_name) as title_name
from {{ ref('stg_title') }}
group by title_id
