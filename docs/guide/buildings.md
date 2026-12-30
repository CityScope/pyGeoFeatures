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
cells = gba.h3_metrics(b, 11)                      # heights, footprint and floor area per cell
```

| Function | Returns |
|---|---|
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
