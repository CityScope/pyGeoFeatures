# Earthquakes

USGS ComCat catalogue, worldwide.

```python
from pygeofeatures import hazards

quakes = hazards.earthquakes((-4, 36, -1, 38), start="1900-01-01", min_magnitude=4)
```

| Column | Content |
|---|---|
| `event_id`, `source`, `source_id` | identifiers |
| `time` | ISO 8601, UTC |
| `magnitude`, `magnitude_type` | size and its scale |
| `depth_km` | depth of the hypocentre, km |
| `place`, `event_type` | description |
| `tsunami` | flag of the catalogue for large events in oceanic regions |

Epicentres inside the area; widen the area for the earthquakes around a place. Small earthquakes are incomplete in old and remote records.
