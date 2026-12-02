-- Latest value of each (region point, day): recent days are reloaded and
-- corrected by Open-Meteo, the most recent ingestion wins.
with ranked as (
    select
        *,
        row_number() over (
            partition by point_code, obs_date order by ingested_at desc
        ) as version_rank
    from {{ source('raw', 'open_meteo_daily') }}
)

select
    point_code,
    obs_date,
    precipitation_sum as precipitation_mm,
    temperature_2m_max as temperature_max_c,
    et0_fao_evapotranspiration as et0_mm,
    precipitation_sum - et0_fao_evapotranspiration as water_balance_mm,
    ingested_at
from ranked
where version_rank = 1
  and (precipitation_sum is null or precipitation_sum >= 0)
  and (temperature_2m_max is null or temperature_2m_max between -30 and 60)