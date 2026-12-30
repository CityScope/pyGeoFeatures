# Land use and protected areas

Land that takes no housing (parks, water, sea, protected areas, forest, industry and transport, public services) and land that can (residential, commercial, farmland). Sources: [table](../sources.md#land-use-and-protected-areas).

```python
from pygeofeatures.landuse.worldwide.osm import cell_shares, coastline, load, sea

areas = load("region.osm.pbf", bbox=(-71.11, 42.36, -71.09, 42.37))   # polygons with `kind`
water = sea(coastline("region.osm.pbf"))                               # on a coast
```

| Function | Returns |
|---|---|
| `load` | areas of kind `park`, `water`, `protected`, `forest`, `industrial` (industry, quarries, ports, railway land, airports, military), `public` (schools, universities, hospitals, public services, cemeteries, sports centres), `residential`, `commercial` (and retail), `farmland` (fields, meadows, orchards, vineyards) |
| `sea` | sea polygons from the coastline |
| `cell_shares` | share of each H3 cell by kind (`<kind>_share`, 0-1), `unbuildable_share` and `landuse` |
| `area_shares` | the same for any polygons (mean of the H3 cells inside) |
| `majority` | `landuse` from the shares: the largest, `other` where nothing is mapped; ties in the order of `CLASSES` |

## Several sources

```python
from pygeofeatures.landuse import load_landuse

areas = load_landuse((-71.11, 42.36, -71.09, 42.37))   # `kind`, `source`
```

[Order and rules](priority.md). The `overture` source gives the same kinds, with the sea.

Official registries are in `pygeofeatures.landuse.regions`. The World Database on Protected Areas is not used: its terms forbid redistribution.
Reading an extract needs the `osm` extra.
