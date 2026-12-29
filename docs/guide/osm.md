# OpenStreetMap

## Source of a request

| Order | Source | When |
|---|---|---|
| 1 | extract on disk (`pbf=` or the cache) | it covers the area |
| 2 | Overpass | no extract, bounding box under `overpass_max_km2` (default 4) |
| 3 | smallest Geofabrik extract, downloaded | otherwise |

```python
from pygeofeatures.osm import choose_source, load_features

area = (-71.11, 42.36, -71.09, 42.37)
print(choose_source(area))
parks = load_features([{"leisure": ["park", "garden"]}], area, overpass_max_km2=0)   # never Overpass
```

## Tags

| Form | Meaning |
|---|---|
| `{"amenity": "school"}` | key with value |
| `{"highway": ["path", "service"]}` | any of the values |
| `{"leisure": "*"}` | any value |
| two keys in one mapping | both |
| list of mappings | any of them |

## Other readers

| Function | Returns |
|---|---|
| `load_ways` | ways node by node |
| `load_relations` | relations with members in order (extract only) |
| `admin_boundary` | administrative area that holds a point |
| `merge_extracts` | several extracts in one |

## Cache

Folder argument, else `PYGEOFEATURES_CACHE_DIR`, else the shared settings of `geohierarchy.cache`; files are in its `osm` sub-folder.
Extracts are kept; features read from them in `features/`; Overpass answers in `overpass/`.
