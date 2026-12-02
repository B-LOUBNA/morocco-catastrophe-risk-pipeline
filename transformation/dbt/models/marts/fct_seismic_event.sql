-- Grain: one physical earthquake (reconciled USGS/EMSC) located within 200 km
-- of a Moroccan regional capital.
with events as (
    select * from {{ ref('int_seismic_events_reconciled') }}
),

nearest_region as (
    select
        e.event_key,
        r.region_key,
        st_distance(st_geogpoint(e.longitude, e.latitude), r.capital_point) / 1000
            as distance_to_capital_km
    from events as e
    cross join {{ ref('dim_region') }} as r
    where true
    qualify row_number() over (
        partition by e.event_key
        order by st_distance(st_geogpoint(e.longitude, e.latitude), r.capital_point)
    ) = 1
)

select
    e.event_key,
    e.emsc_event_id,
    e.usgs_event_id,
    e.source_coverage,
    date(e.event_time) as date_key,
    n.region_key,
    mc.magnitude_class,
    e.event_time,
    e.magnitude,
    e.magnitude_type,
    e.usgs_magnitude,
    e.usgs_review_status,
    e.latitude,
    e.longitude,
    e.depth_km,
    round(n.distance_to_capital_km, 1) as distance_to_capital_km
from events as e
inner join nearest_region as n on n.event_key = e.event_key
inner join {{ ref('dim_magnitude_class') }} as mc
    on e.magnitude >= mc.min_magnitude and e.magnitude < mc.max_magnitude
where n.distance_to_capital_km <= 200