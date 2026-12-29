# Urbanization

Degree of urbanisation of every 1 km cell (GHS-SMOD). No key; the global file is downloaded once. Classes: [How it works](../theory/index.md#degree-of-urbanisation).

```python
import geopandas as gpd
from shapely.geometry import box
from pygeofeatures import urbanization

area = gpd.GeoDataFrame(geometry=[box(-71.11, 42.36, -71.09, 42.37)], crs=4326)
cells = urbanization.load(area)                  # lon, lat, smod, cls
cls = urbanization.sample([-71.1], [42.365])     # class 1-4 at points, 0 = no land
```

| Function | Returns |
|---|---|
| `load` | 1 km cells of an area |
| `sample`, `sample_smod` | class or GHSL code at points |
| `polygon_resolution` | high / medium / low / very low label of each polygon |
