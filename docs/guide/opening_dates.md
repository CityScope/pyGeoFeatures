# Opening dates

When a station, stop or road opened.

```python
import geopandas as gpd
from pygeofeatures.transport import existed, opening_dates

stops = gpd.GeoDataFrame({"mode": ["metro"]}, geometry=gpd.points_from_xy([-3.6951], [40.3911]), crs=4326)
dated = opening_dates(stops, (-3.75, 40.33, -3.65, 40.42))
print(dated[["start_date", "bound", "source", "distance_m"]])
print(existed(dated, "2005-01-01"))
```

## Sources

| Order | Source | Start | End |
|---|---|---|---|
| 1 | Wikidata | earliest of P1619 and P729, else of P571 (all ranks but deprecated) | P3999, else P576 |
| 2 | OpenStreetMap stations and stops | `start_date`, else `opening_date` | `end_date` |
| 3 | OpenStreetMap roads, `bus` points only | `start_date`, else `opening_date` | not used |

P571 (inception) is reported as exact but may be the start of building: check `source`.

## Original opening

| Case | Start |
|---|---|
| several dates or sources | the earliest |
| value marked as rebuild or reopening | not an opening; other sources count only if earlier |
| only opening year of an item under reconstruction | the same |
| rail, metro, tram namesake within 300 m (predecessor) | the earliest of both |
| opened up to 2 years after the closing of an undated predecessor | unknown |

`rebuilt` of a station table holds the rejected date. Dates of lines are not used: a line is older than its later stations.

## Matching

| Rule | Default |
|---|---|
| same mode, nearest | rail 300 m, metro 200 m, tram 100 m, bus 50 m (`max_distance`) |
| nearest road | 30 m (`road_distance`) |
| names | only between candidates within 10 m of the nearest |
| several sources | the earliest start |
| nearest candidate without dates | a farther one is never used |
| disused or abandoned, no closing date | ignored |

## Columns

| Column | Meaning |
|---|---|
| `start_date`, `end_date` | `2007`, `2007-04` or `2007-04-21`: the length is the precision |
| `bound` | of the start: `exact`; `upper` = existed by then; `lower` = not before then (road of a bus stop) |
| `source`, `source_id`, `distance_m` | where it comes from |

No match leaves all of them empty.

## `existed(dates, day)`

| Value | When |
|---|---|
| `True` | start (`exact` or `upper`) before the day and not closed before it |
| `False` | closed before the day, or start (`exact` or `lower`) after it |
| missing | anything else, also a year or month that holds the day |

So a road date can show that a bus stop did not exist, never that it did.

## Tables

`load_wikidata_stations`, `load_osm_stations` and `load_osm_roads` of `pygeofeatures.transport.stations` and `.roads` return the sources alone.
Wikidata answers are cached in `pygeofeatures/wikidata` of the shared cache.
