# Terrain

Elevation model of an area as a cached GeoTIFF. [Sources](../sources.md#terrain).

```python
import geopandas as gpd
from shapely.geometry import box
from pygeofeatures import terrain
from pygeofeatures.terrain.tiles import write_terrarium_tiles

area = gpd.GeoDataFrame(geometry=[box(-71.11, 42.36, -71.09, 42.37)], crs=4326)
dem = terrain.load(area)                                        # COP30; source="SRTMGL1" for another model
write_terrarium_tiles(dem, "tiles", tuple(area.total_bounds))   # z/x/y.png for a 3D map
```

OpenTopography needs a key, `OPENTOPOGRAPHY_API_KEY`, or `opentopography` in `~/.config/ptlos/api_keys.json` (`pygeofeatures.api_keys`).

## Models without a key

```python
path = terrain.load(area, source="gedtm30")   # with the margin of load
path = terrain.fabdem.download(area)          # the box of the area only
```

| `source` | Module | Surface | Coverage | Licence |
|---|---|---|---|---|
| `copernicus` | `terrain.copernicus_dem` | surface model, with buildings and trees | worldwide land, a few areas withheld | Copernicus DEM licence, free with attribution |
| `fabdem` | `terrain.fabdem` | bare earth | 60 S to 80 N | CC BY-NC-SA 4.0, **non commercial use only** |
| `gedtm30` | `terrain.gedtm30` | bare earth | 65 S to 85 N | CC BY 4.0 |
| `gem15` | `terrain.gem15`, 15 m | bare earth | 60 S to 84 N, without Russia, China, Mongolia, Greenland and Antarctica | CC BY 4.0, cite "This dataset is produced by Google" |
| `gem15_dsm` | the same with `band="dsm"` | surface model, with buildings and trees | the same | the same |

FABDEM is never a default. It is used only when named.

All give metres above the EGM2008 geoid and nodata -32767 where the source has no data. The first three have pixels of 1 arc second in latitude.

Each file keeps its source and pixel size. Put them beside the values you sample.

```python
from pygeofeatures.clients import raster
points["elevation_m"] = raster.sample(dem, points)
points = points.assign(**raster.describe(dem))   # source, resolution_m
```
The GEDTM30 file declares a scale of 0.1, but its values are already metres, so they are not scaled.

### GEM-15

```python
ground = terrain.gem15.download(area)               # bare earth
surface = terrain.gem15.download(area, band="dsm")  # mean surface height of each pixel
```

| Item | Value |
|---|---|
| Version | 1.1, experimental and under review |
| Bands | `dtm`, `dsm`, `dsm_percentile_5`, `dsm_percentile_50`, `dsm_percentile_95`, `dsm_std` |
| Grid | UTM zone of the centre of the area, 15 m. The pixels are the published ones. Only a neighbour zone is resampled |
| Images | stereo satellite images up to 2024. The ground is predicted by a model |
| Empty pixels | water with a 9 m buffer, snow, ice, and other surfaces without texture |
| Tall buildings | often not well captured above 50 m |
| India | v1.0 heights have an offset required by Indian rules. The page of v1.1 does not mention it |

[GEM-15](../theory/references.md).
