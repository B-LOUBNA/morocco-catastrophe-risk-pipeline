-- Q2: How many drought months did each region suffer per agricultural campaign
--     (September -> August)? Is drought becoming more frequent?
select
    r.region_name,
    d.campaign_start_year,
    countif(f.is_drought_month) as n_drought_months,
    round(sum(f.precipitation_mm), 1) as campaign_precipitation_mm,
    round(sum(f.water_balance_mm), 1) as campaign_water_balance_mm
from {{ ref('fct_climate_monthly') }} as f
inner join {{ ref('dim_region') }} as r using (region_key)
inner join {{ ref('dim_date') }} as d using (date_key)
group by r.region_name, d.campaign_start_year
order by r.region_name, d.campaign_start_year