-- Q4: Which regions combine seismic AND drought exposure? A simple ranking an
--     insurer could use to prioritise EVCAT and agricultural cover reviews.
-- Seismic score = M4+ events per year since 2010; drought score = share of
-- drought months over the last 5 complete campaigns.
with seismic as (
    select
        region_key,
        countif(magnitude >= 4 and date_key >= '2010-01-01')
            / (extract(year from current_date()) - 2010 + 1) as m4_events_per_year
    from {{ ref('fct_seismic_event') }}
    group by region_key
),

drought as (
    select
        f.region_key,
        safe_divide(countif(f.is_drought_month), count(*)) as drought_month_share
    from {{ ref('fct_climate_monthly') }} as f
    inner join {{ ref('dim_date') }} as d using (date_key)
    where d.campaign_start_year between extract(year from current_date()) - 6
        and extract(year from current_date()) - 2
    group by f.region_key
)

select
    r.region_name,
    round(coalesce(s.m4_events_per_year, 0), 2) as m4_events_per_year,
    round(coalesce(dr.drought_month_share, 0), 2) as drought_month_share,
    rank() over (order by coalesce(s.m4_events_per_year, 0) desc) as seismic_rank,
    rank() over (order by coalesce(dr.drought_month_share, 0) desc) as drought_rank
from {{ ref('dim_region') }} as r
left join seismic as s using (region_key)
left join drought as dr using (region_key)
order by seismic_rank + drought_rank