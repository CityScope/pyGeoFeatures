# Land use and protected areas

Land that cannot take housing: parks, water, sea, protected areas, forest. Farmland is buildable. Sources: [table](../sources.md#land-use-and-protected-areas).

```python
from pygeofeatures.landuse.worldwide.osm import cell_shares, coastline, load, sea

areas = load("region.osm.pbf", bbox=(-71.11, 42.36, -71.09, 42.37))   # polygons with `kind`
water = sea(coastline("region.osm.pbf"))                               # on a coast
```

| Function | Returns |
|---|---|
| `load` | areas of kind `park`, `water`, `protected`, `forest` |
| `sea` | sea polygons from the coastline |
| `cell_shares` | share of each H3 cell by kind, and `unbuildable_share` |

Official registries are in `pygeofeatures.landuse.regions`. The World Database on Protected Areas is not used: its terms forbid redistribution.
Reading an extract needs the `osm` extra.
