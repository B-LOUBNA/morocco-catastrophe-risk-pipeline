-- Q5: How often does USGS revise its events after publication (SCD2 history)?
--     Revisions change magnitude/position, so loss estimates must use the latest
--     version. The history grows with every daily snapshot.
select
    event_id,
    count(*) as n_versions,
    min(magnitude) as min_magnitude,
    max(magnitude) as max_magnitude,
    max(magnitude) - min(magnitude) as magnitude_change,
    max(dbt_valid_from) as last_revision_seen_at
from {{ ref('snap_usgs_events') }}
group by event_id
having count(*) > 1
order by magnitude_change desc