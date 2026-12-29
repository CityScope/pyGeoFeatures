# Terrain

Elevation model of an area as a cached GeoTIFF. Source: [OpenTopography](../sources.md#terrain).

```python
import geopandas as gpd
from shapely.geometry import box
from pygeofeatures import terrain
from pygeofeatures.terrain.tiles import write_terrarium_tiles

area = gpd.GeoDataFrame(geometry=[box(-71.11, 42.36, -71.09, 42.37)], crs=4326)
dem = terrain.load(area)                                        # COP30; source="SRTMGL1" for another model
write_terrarium_tiles(dem, "tiles", tuple(area.total_bounds))   # z/x/y.png for a 3D map
```

The only source that needs a key: `OPENTOPOGRAPHY_API_KEY`, or `opentopography` in `~/.config/ptlos/api_keys.json` (`pygeofeatures.api_keys`).
