# Geology

Geological data of an area as published. Nothing is filled, inferred or derived. No key is needed.

| Function | Returns | Source |
|---|---|---|
| `geology.load_faults` | fault lines | [GEM](../sources.md#geology) and your own tables |
| `geology.faults.read_faults` | your fault map in the common columns | your file |
| `slab2.download` | GeoTIFF of subduction slab geometry | USGS Slab2 |
| `geology.vs30.download` | GeoTIFF of Vs30 | USGS |
| `geology.units.load` | geological map polygons | Macrostrat |
| `geology.units.read`, `read_raster` | your geological map | your file |

An area is a GeoDataFrame, a geometry in EPSG:4326 or `(west, south, east, north)`.

## Faults

```python
from pygeofeatures import geology

area = (-71.6, 42.0, -70.6, 42.8)       # around Cambridge
faults = geology.load_faults(area)
faults[["fault_name", "slip_sense", "dip_deg", "net_slip_rate_mm_yr"]]
```

An area without a mapped fault, such as this one, gives an empty table with the same columns.

Every table has `source`, the columns below and the columns as published. A missing value is null.

| Column | Unit | Range |
|---|---|---|
| `fault_id`, `fault_name` | | |
| `slip_sense` | | |
| `dip_deg`, `rake_deg` | degrees | yes |
| `dip_direction_deg` | degrees clockwise from north | |
| `upper_depth_km`, `lower_depth_km` | km below surface | yes |
| `net_slip_rate_mm_yr`, `strike_slip_rate_mm_yr` | mm/yr | yes |
| `vert_sep_rate_mm_yr`, `shortening_rate_mm_yr` | mm/yr | yes |

A column with a range comes with `_min` and `_max`. A published `"(best,min,max)"` text fills the three of them.

### Several sources

Sources are given best first. Put a local map before GEM.

```python
local = geology.faults.read_faults("faults.gpkg", mapping={"fault_name": "Name", "dip_deg": "Dip"})
faults = geology.load_faults(area, sources={"local": local, "gem": None})
```

A trace of a worse source is added when at least half of its length (`min_outside`) is farther than `buffer_m` from the better traces.

The buffer is 1000 m by default. Traces of maps drawn at a small scale are displaced by hundreds of metres. A smaller buffer keeps the same fault twice. A larger one may drop a parallel branch.

## Subduction slab

```python
from pygeofeatures.geology.faults.worldwide import slab2

path = slab2.download((-86, 8, -82, 11))   # a subduction zone; Cambridge has none
```

| Band | Value |
|---|---|
| `depth_km` | depth of the interface, km, positive down |
| `dip_deg` | dip, degrees |
| `strike_deg` | strike, degrees |

The grid step is 0.05 degrees. Cells without a slab are NaN. Zones are chosen by their approximate boxes, `region` sets them.

## Vs30

```python
path = geology.vs30.download(area)   # m/s, 30 arc seconds
```

The values come from a topographic slope proxy with regional maps embedded. Water is published as 600 m/s.

## Geological units

```python
units = geology.units.load(area)                  # map_id, name, lith, age, ref_title...
own = geology.units.read("map.shp", aoi=area)     # your vector map
```

The units are read from map tiles, so outlines are simplified to the zoom. `zoom` sets it. Without it, coarser zooms are tried where the fine ones are empty. The maps and their scales differ between places.

## Values on your geometries

```python
from pygeofeatures.clients.raster import sample

buildings["vs30"] = sample(path, buildings, "mean")   # buildings: a GeoDataFrame
```
