-- Earthquake severity classes (standard magnitude bands).
select *
from unnest([
    struct('minor' as magnitude_class, 0.0 as min_magnitude, 4.0 as max_magnitude, 1 as severity_rank),
    ('light', 4.0, 5.0, 2),
    ('moderate', 5.0, 6.0, 3),
    ('strong', 6.0, 7.0, 4),
    ('major', 7.0, 10.1, 5)
])