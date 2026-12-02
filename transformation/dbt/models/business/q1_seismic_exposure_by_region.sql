-- Q1: Which Moroccan regions are the most exposed to potentially damaging
--     earthquakes (magnitude >= 4), and how strong was the worst one?
select
    r.region_name,
    count(*) as n_events_m4_plus,
    countif(f.magnitude >= 5) as n_events_m5_plus,
    max(f.magnitude) as max_magnitude,
    max(f.event_time) as last_event_time
from {{ ref('fct_seismic_event') }} as f
inner join {{ ref('dim_region') }} as r using (region_key)
where f.magnitude >= 4
group by r.region_name
order by n_events_m5_plus desc, n_events_m4_plus desc