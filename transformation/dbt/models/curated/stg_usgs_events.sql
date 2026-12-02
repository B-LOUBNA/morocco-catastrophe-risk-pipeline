-- Latest version of each USGS event, parsed from the raw GeoJSON payload.
with ranked as (
    select
        *,
        row_number() over (
            partition by event_id order by updated_ms desc, ingested_at desc
        ) as version_rank
    from {{ source('raw', 'usgs_events') }}
)

select
    event_id,
    timestamp_millis(cast(json_value(payload, '$.properties.time') as int64)) as event_time,
    timestamp_millis(updated_ms) as updated_at,
    safe_cast(json_value(payload, '$.properties.mag') as float64) as magnitude,
    json_value(payload, '$.properties.magType') as magnitude_type,
    json_value(payload, '$.properties.status') as review_status,
    json_value(payload, '$.properties.place') as place,
    safe_cast(json_value(payload, '$.geometry.coordinates[0]') as float64) as longitude,
    safe_cast(json_value(payload, '$.geometry.coordinates[1]') as float64) as latitude,
    safe_cast(json_value(payload, '$.geometry.coordinates[2]') as float64) as depth_km,
    ingested_at
from ranked
where version_rank = 1
  and safe_cast(json_value(payload, '$.properties.mag') as float64) between 0 and 10