-- Calendar dimension, with the Moroccan agricultural campaign (September -> August).
select
    d as date_key,
    extract(year from d) as year,
    extract(quarter from d) as quarter,
    extract(month from d) as month,
    format_date('%B', d) as month_name,
    date_trunc(d, month) as month_start,
    if(extract(month from d) >= 9, extract(year from d), extract(year from d) - 1)
        as campaign_start_year,
    extract(month from d) in (10, 11, 12, 1, 2, 3, 4) as is_wet_season
from unnest(generate_date_array('2000-01-01', date_add(current_date(), interval 1 year))) as d