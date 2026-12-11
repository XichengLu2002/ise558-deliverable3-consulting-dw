-- dim_business_unit: Type 1 reference dimension
select
    cast(business_unit_id as integer) as business_unit_id,
    any_value(unit_name) as unit_name
from {{ ref('stg_business_unit') }}
group by business_unit_id
