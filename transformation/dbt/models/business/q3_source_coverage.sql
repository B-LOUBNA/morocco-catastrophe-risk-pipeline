-- Q3: How complementary are USGS and EMSC? Share of earthquakes seen by both
--     sources or by only one, per magnitude class (data-quality question).
select
    mc.magnitude_class,
    mc.severity_rank,
    f.source_coverage,
    count(*) as n_events,
    round(100 * count(*) / sum(count(*)) over (partition by mc.magnitude_class), 1)
        as pct_of_class
from {{ ref('fct_seismic_event') }} as f
inner join {{ ref('dim_magnitude_class') }} as mc using (magnitude_class)
group by mc.magnitude_class, mc.severity_rank, f.source_coverage
order by mc.severity_rank, f.source_coverage