-- Moroccan regions (12), represented by their regional capital.
select
    region_code as region_key,
    region_name,
    capital_name,
    capital_latitude,
    capital_longitude,
    st_geogpoint(capital_longitude, capital_latitude) as capital_point
from {{ ref('regions') }}