# Overture Maps

Every [Overture](https://docs.overturemaps.org/schema/) type, read for one area from the public files. No key.

```python
from pygeofeatures import overture

area = (-71.11, 42.36, -71.09, 42.37)
places = overture.load("place", area)
segments = overture.load("segment", area, release=None, cache_dir=None)
```

| Type | Holds |
|---|---|
| `address` | address points |
| `bathymetry` | sea depth polygons |
| `building`, `building_part` | footprints, heights, floors |
| `connector`, `segment` | street, rail and water network |
| `division`, `division_area`, `division_boundary` | administrative areas and borders |
| `infrastructure` | transit stops and stations, bridges, power, barriers, street furniture |
| `land`, `land_cover`, `land_use` | natural features, satellite land cover, land use |
| `place` | points of interest |
| `water` | rivers, lakes, sea |

| Item | Rule |
|---|---|
| Result | features that touch the area, EPSG:4326, `id` and the columns of `overture.COLUMNS[kind]` |
| `columns` | schema columns to read instead of the defaults |
| Nested fields | `names` to `name`, `sources` to `source_dataset` and `record_id`, `taxonomy` to `category_primary`, `basic_category` to `category`, `addresses` to `address`, `source_tags` to a `dict` |
| Release | the newest unless `release` is given. Only the latest releases stay online |
| Cache | one file per release, type, area and columns in the `overture` cache folder or `cache_dir`. The name of the newest release is asked once a day |
| Licence | per theme and per source ([attribution](https://docs.overturemaps.org/attribution/)). ODbL for data from OpenStreetMap, CDLA Permissive 2.0 for most places. Each row names its dataset |

## Topics with an Overture source

| Topic | Function | Result |
|---|---|---|
| Land use | `landuse.worldwide.overture.load` | `kind`, polygons, sea included |
| Street lines | `transport.streets.worldwide.overture.load_lines` | `highway`, `name` |
| Tracks | `transport.railways.worldwide.overture.load_railways` | the columns of the OpenStreetMap tracks |
| Roads | `transport.roads.load_overture_roads` | the columns of `load_osm_roads` |
| Stations, stops | `transport.stations.load_overture_stations`, `load_overture_stops` | the columns of the OpenStreetMap tables |
| Points of interest | `poi.worldwide.overture.load_pois` | tags `amenity`, `shop`, `leisure`, `healthcare`, `highway` |
| Green areas | `poi.worldwide.overture.green_polygons` | polygons |
| Education | `education.load_overture` | the education schema |

## What Overture lacks

| Missing | Effect |
|---|---|
| Transit lines and the stops they call at | use OpenStreetMap |
| Opening and closing dates | dates are null |
| Sidings and yards mark | `service` is null and all tracks are kept |
| School ownership and students | null |
| Land use drawn only as tags of buildings (town halls, police, libraries) | not in `public` |
| Queries by any tag | only the named categories of points of interest |

Places are not curated like map features. Filter by `confidence` with `min_confidence`.
