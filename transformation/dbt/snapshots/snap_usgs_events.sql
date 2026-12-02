-- SCD Type 2 history of USGS events: USGS revises magnitude, position and
-- review status (automatic -> reviewed). Each revision becomes a new version.
{% snapshot snap_usgs_events %}
{{
    config(
        target_schema='snapshots',
        unique_key='event_id',
        strategy='timestamp',
        updated_at='updated_at',
    )
}}
select
    event_id,
    event_time,
    updated_at,
    magnitude,
    magnitude_type,
    review_status,
    latitude,
    longitude,
    depth_km
from {{ ref('stg_usgs_events') }}
{% endsnapshot %}