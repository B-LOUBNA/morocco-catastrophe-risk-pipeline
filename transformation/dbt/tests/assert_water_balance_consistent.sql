-- Monthly water balance must equal precipitation minus evapotranspiration.
select region_key, date_key
from {{ ref('fct_climate_monthly') }}
where abs(water_balance_mm - (precipitation_mm - et0_mm)) > 0.01