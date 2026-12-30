# Buildings

One row per building, one schema (`buildings/global_schema.json`). Sources: [table](../sources.md#buildings).

```python
import geopandas as gpd
from shapely.geometry import box
from pygeofeatures import buildings
from pygeofeatures.buildings.worldwide import gba

area = gpd.GeoDataFrame(geometry=[box(-71.095, 42.362, -71.09, 42.366)], crs=4326)   # Cambridge, Massachusetts
b = buildings.load_buildings("USA", area)          # sources of the country, then GlobalBuildingAtlas
b = gba.fill_heights(gba.load_buildings(area))     # footprints and heights only
small = gba.read_area(area)                        # the same for a small area, without the tiles of several GB
cells = gba.h3_metrics(b, 11)                      # heights, footprint and floor area per cell
```

## All sources by priority

```python
b = buildings.load_buildings_by_priority(area)              # footprints and heights
f = buildings.load_footprints(area, sources=["overture", "osm"], buffer_m=5)
b.attrs["sources"]        # buildings read and added per source, or its error
b.attrs["floor_height"]   # floor height used per step
```

Order: the official cadasters of the country, `overture`, `osm`, `gba`, `microsoft`. A footprint of a worse source is added when it does not touch any better footprint plus 5 m. Inside one source, a footprint that overlaps a larger one is deleted. The sources are read with a margin of 100 m and joined first. Then the buildings with their inner point in the area are kept, so a building on the edge is never replaced by its copy in a worse source. [Rules](../theory/index.md#footprints-by-priority).

| Order of height | Value |
|---|---|
| 1 | cadaster height |
| 2 | cadaster floors × F |
| 3 | Overture height |
| 4 | OpenStreetMap height |
| 5 | Overture floors × F |
| 6 | OpenStreetMap floors × F |
| 7 | GEM-15 height (15 m surface minus ground) |
| 8 | GlobalBuildingAtlas height (modelled) |
| 9 | Microsoft height (modelled) |

GEM-15 gives heights and no footprints. Buildings that share a 15 m pixel are solved together. To leave it out, name the other sources in `sources`. [Rules](../theory/index.md#heights-from-a-15-m-surface-model).

GHS-BUILT-H (`ghsl`) is the average height of the buildings of each cell of about 100 m. It is a statistic, so every building of a cell gets the same value. It is not used unless you name it in `sources`, and it goes last.

A building of a source gives its value to a footprint when it covers at least half of it. With several, the one that covers most of it.

`keep_source_values=True` adds `<source>_height_m`, `<source>_floors_above` and `<source>_year_built` for every source with some value.

`buildings.source_heights(footprints, "gba")` gives the height of one source to footprints you already have.

| Extra column | |
|---|---|
| `height_source` | source of `height_m` |
| `height_method` | `height` or `floors` |
| `floor_height_m` | F used with `floors`, else null |
| `floors_source` | source of `floors_above` |
| `source_dataset` | dataset behind an Overture row |

| Argument | Default | |
|---|---|---|
| `country` | found from the area with Nominatim | ISO3 code that selects the cadasters. One country per call |
| `sources` | all | keys in order of priority |
| `buffer_m` | 5 | metres around better footprints |
| `min_buildings` | 50 | F is measured with more buildings than this |
| `floor_height_m` | 3 | F otherwise |

A source that fails is left out, logged and reported in `attrs`. Sources made of points are not used.

## Your own footprints

```python
from pygeofeatures.buildings import OwnLayer, load_buildings_by_priority

b = load_buildings_by_priority(area, own={"survey": "survey.gpkg"})   # first
mapped = OwnLayer("survey.gpkg", columns={"HEIGHT": "height_m"}, id_column="REF", keep_columns=True)
b = load_buildings_by_priority(area, own={"survey": mapped}, sources=["overture", "survey", "osm"])   # after Overture
```

| `OwnLayer` field | Default | |
|---|---|---|
| `data` | | GeoDataFrame or file with a coordinate system |
| `columns` | none | `{your column: schema column}` |
| `id_column` | `building_id` | your building id |
| `keep_columns` | `False` | also return your other columns |

A layer not named in `sources` goes first. Its name is its `source`. Values it does not have stay null. Its heights and floors follow its place in the order. `own_layer` returns a layer in the schema without any download.

## Gaps of your layer

```python
b = load_buildings_by_priority(area, own={"survey": mapped}, gaps=True)
```

For a layer that misses buildings in some places. The area is cut into square cells. A cell is incomplete when the other sources have at least 3 buildings in it and more than twice yours. The sources ranked below your layer only add footprints in those cells. Without `gaps` they add them everywhere. Change the limits with `gaps=GapRule(cell_m=250, ratio=2, min_count=3)`. `gap_areas` returns the cells.

## Footprints on non-building areas

```python
b = load_buildings_by_priority(area, veto=True)
b = load_buildings_by_priority(area, veto=["water", "road", "park"], veto_overlap=0.5)
```

A footprint is dropped when more than `veto_overlap` of it lies on such areas of a better source. Only Overture and OpenStreetMap map them. So cadasters and Overture footprints stay, OpenStreetMap ones are checked against Overture, GlobalBuildingAtlas and Microsoft ones against both.

| Area types |
|---|
| `water`, `wetland`, `beach`, `park`, `green`, `sports`, `playground`, `plaza`, `parking`, `cemetery`, `farmland`, `airfield`, `quarry`, `rock`, `road`, `railway` |

Roads and rail are corridors with the width of their class. Tunnels, footways, paths, cycleways and tracks do not count. `plaza` comes from Overture only. The sea comes from Overture only. `non_building_areas("osm", area)` returns the areas of one source.

Rows left out are counted in `attrs["sources"]` as `vetoed` and `outside_gaps`. The cells are in `gap_areas` of your first layer. Footprints left out still give heights to the ones that match them.

## Ids and sources

```python
from pygeofeatures.buildings import list_sources, unique_ids

b["id"] = unique_ids(b)     # <source>/<building_id>, unique
list_sources()              # name, licence, url, citation, countries, default
```

| Function | Returns |
|---|---|
| `load_footprints` | footprints of every source by priority |
| `complete_heights` | heights and floors for footprints, from tables you give |
| `unmix.gem15_heights` | GEM-15 height of each footprint |
| `worldwide.ghsl_height.download`, `heights` | GHS-BUILT-H raster of an area, and its value on each footprint |
| `load_buildings_by_priority` | both steps, each source read once |
| `source_heights` | height of one source on your footprints |
| `load_buildings` | sources best first; an H3 cell of an earlier source is not filled again |
| `load` | one source |
| `buildings_with_heights` | footprints with height and built area |
| `existing_share` | per H3 cell and year, share of floor area already built (no `year_built` = existing; demolished buildings missing) |

| Column | |
|---|---|
| `building_id`, `source`, `country` | identity |
| `footprint_m2`, `floors_above`, `floors_below`, `height_m` | size |
| `built_area_m2`, `built_area_method` | floor area and how it was found |
| `use_class`, `use_original` | unified and source use |
| `dwellings`, `units`, `population_night`, `population_day`, `year_built` | contents |

Unknown values are null. No building source needs a key.
