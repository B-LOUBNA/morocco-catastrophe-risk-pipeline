-- Latest version of each EMSC event, parsed from the raw GeoJSON payload.
with ranked as (
    select
        *,
        row_number() over (
            partition by event_id
            order by safe_cast(last_update as timestamp) desc, ingested_at desc
        ) as version_rank
    from {{ source('raw', 'emsc_events') }}
)

select
    event_id,
    safe_cast(json_value(payload, '$.properties.time') as timestamp) as event_time,
    safe_cast(last_update as timestamp) as updated_at,
    safe_cast(json_value(payload, '$.properties.mag') as float64) as magnitude,
    json_value(payload, '$.properties.magtype') as magnitude_type,
    json_value(payload, '$.properties.flynn_region') as place,
    safe_cast(json_value(payload, '$.properties.lon') as float64) as longitude,
    safe_cast(json_value(payload, '$.properties.lat') as float64) as latitude,
    safe_cast(json_value(payload, '$.properties.depth') as float64) as depth_km,
    ingested_at
from ranked
where version_rank = 1
  and safe_cast(json_value(payload, '$.properties.mag') as float64) between 0 and 10