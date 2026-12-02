-- An earthquake cannot happen in the future: any row here is a parsing/timezone bug.
select event_key, event_time
from {{ ref('fct_seismic_event') }}
where event_time > current_timestamp()