# Combining sources

`pygeofeatures.priority.combine` joins sources ordered best first. The first is kept whole. An element of a later one is added only where the better ones have nothing within the buffer.

| Rule | For | An element is added when |
|---|---|---|
| `touch` | footprints | it does not touch any better element plus the buffer |
| `clip` | land polygons | the part outside the better elements plus the buffer is added |
| `length` | lines | at least half of its length is outside the buffer |
| `distance` | points | no better element of the same category is within the buffer |

Lines use `length` because a new street touches the network it joins. `touch` would never add one.

## Topics

| Function | Order | Buffer | Rule |
|---|---|---|---|
| `landuse.load_landuse` | `miteco`, `overture`, `osm` | 0 m | `clip` |
| `poi.load_green_areas` | `overture`, `osm` | 0 m | `clip` |
| `transport.streets.load_streets` | `overture`, `osm` | 20 m | `length` |
| `transport.railways.load_tracks` | `overture`, `osm` | 20 m | `length` |
| `transport.roads.load_roads` | `overture`, `osm` | 20 m | `length` |
| `transport.stations.load_stations`, `load_stops` | `overture`, `osm` | 20 m | `distance`, same mode |
| `poi.load_places` | `overture`, `osm` | 20 m | `distance`, same category |
| `education.load_schools` | `es_rcd`, `overture`, `osm` | 20 m | `distance`, same stage |

`miteco` and `es_rcd` are asked only for areas near Spain. `miteco` downloads about 260 MB once.

Land use keeps the overlaps of one source. `majority` and `cell_shares` settle them by the order of the classes. Protected areas are combined apart from uses, so they never cut one.

## Footprints

`buildings.load_buildings_by_priority` also takes your own layers (`own`), can limit the other sources to the gaps of your layers (`gaps`) and can drop footprints on water, roads or parks (`veto`). All are off by default. [Details](buildings.md#your-own-footprints).

## Your own sources

Every function of the table, `geology.load_faults` and the building functions take `own`. Your sources go first, or where `sources` names them.

```python
from pygeofeatures.transport.streets import load_streets

area = (-71.11, 42.36, -71.09, 42.37)
streets = load_streets(area, own={"city": "city_streets.gpkg"})                                          # first
streets = load_streets(area, own={"city": "city_streets.gpkg"}, sources=["overture", "city", "osm"])     # after Overture
streets = load_streets(area, sources=["osm", "overture"], buffer_m=10)                                   # another order
```

A source is a GeoDataFrame or a file. Elements outside the area are left out. Land use needs the column `kind`, places `category`, stations and stops `mode`.

`sources` can also be `{name: table}` in order. A table can be a function, and `None` is the built-in source.

## Result

Every row has `source`. Buildings also have `height_source` and `floors_source`, because a footprint can take them from another source. Rasters keep their source and pixel size in the file, `clients.raster.describe(path)` reads them. Roads keep the detail of their dates, such as `osm:start_date`.

`attrs["sources"]` gives per source the elements read and added. A source that fails is skipped with a warning and its `error` is stored there.

```python
streets.attrs["sources"]   # {"overture": {"read": 120, "added": 120}, "osm": {"read": 130, "added": 6}}
```
