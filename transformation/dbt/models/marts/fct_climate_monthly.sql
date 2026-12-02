-- Grain: one region x one month. Drought signal = precipitation compared with
-- the region's own average for that calendar month (baseline 2010 -> today).
with monthly as (
    select
        point_code as region_key,
        date_trunc(obs_date, month) as month_start,
        count(*) as n_days,
        sum(precipitation_mm) as precipitation_mm,
        sum(et0_mm) as et0_mm,
        sum(water_balance_mm) as water_balance_mm,
        avg(temperature_max_c) as avg_temperature_max_c
    from {{ ref('stg_open_meteo_daily') }}
    group by 1, 2
),

climatology as (
    select
        region_key,
        extract(month from month_start) as calendar_month,
        avg(precipitation_mm) as normal_precipitation_mm
    from monthly
    where n_days >= 28  -- complete months only
    group by 1, 2
)

select
    m.region_key,
    m.month_start as date_key,
    m.n_days,
    m.precipitation_mm,
    m.et0_mm,
    m.water_balance_mm,
    m.avg_temperature_max_c,
    c.normal_precipitation_mm,
    safe_divide(m.precipitation_mm, c.normal_precipitation_mm) as precipitation_ratio,
    -- drought month: wet-season month with less than half of the normal rain
    (
        extract(month from m.month_start) in (10, 11, 12, 1, 2, 3, 4)
        and safe_divide(m.precipitation_mm, c.normal_precipitation_mm) < 0.5
    ) as is_drought_month
from monthly as m
inner join climatology as c
    on c.region_key = m.region_key
    and c.calendar_month = extract(month from m.month_start)