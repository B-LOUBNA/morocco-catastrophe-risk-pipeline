-- One row per physical earthquake. EMSC and USGS report the same event under
-- different ids: they are matched when <= 60 s and <= 50 km apart.
with usgs as (
    select * from {{ ref('stg_usgs_events') }}
),

emsc as (
    select * from {{ ref('stg_emsc_events') }}
),

candidates as (
    select
        e.event_id as emsc_event_id,
        u.event_id as usgs_event_id,
        abs(timestamp_diff(e.event_time, u.event_time, second)) as gap_seconds
    from emsc as e
    inner join usgs as u
        on abs(timestamp_diff(e.event_time, u.event_time, second)) <= 60
        and st_distance(
            st_geogpoint(e.longitude, e.latitude),
            st_geogpoint(u.longitude, u.latitude)
        ) <= 50000
),

-- keep only one-to-one best matches (closest in time on both sides)
matches as (
    select emsc_event_id, usgs_event_id
    from candidates
    where true
    qualify row_number() over (partition by emsc_event_id order by gap_seconds) = 1
        and row_number() over (partition by usgs_event_id order by gap_seconds) = 1
)

select
    e.event_id as event_key,
    e.event_id as emsc_event_id,
    m.usgs_event_id,
    if(m.usgs_event_id is null, 'emsc_only', 'both') as source_coverage,
    e.event_time,
    e.magnitude,
    e.magnitude_type,
    e.latitude,
    e.longitude,
    e.depth_km,
    u.magnitude as usgs_magnitude,
    u.review_status as usgs_review_status
from emsc as e
left join matches as m on m.emsc_event_id = e.event_id
left join usgs as u on u.event_id = m.usgs_event_id

union all

select
    u.event_id as event_key,
    cast(null as string) as emsc_event_id,
    u.event_id as usgs_event_id,
    'usgs_only' as source_coverage,
    u.event_time,
    u.magnitude,
    u.magnitude_type,
    u.latitude,
    u.longitude,
    u.depth_km,
    u.magnitude as usgs_magnitude,
    u.review_status as usgs_review_status
from usgs as u
where u.event_id not in (select usgs_event_id from matches)