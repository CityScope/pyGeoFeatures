# How it works

| Step | Rule |
|---|---|
| Choice of extract | smallest [Geofabrik](references.md) region that covers the area (at most a share of 0.0001 of it outside); a file on disk of a region up to 3 times larger is used by `download_geofabrik` |
| Areas | a closed way is an area when `area=yes` or it has one of `AREA_KEYS`; `area=no` keeps a line |
| Relations | area when the outer ways close (inner ways are holes), else lines or points |
| Size of a request | geodesic area of the bounding box on the WGS 84 ellipsoid |
| Overpass | elements in the box and areas that hold its centre; calls at least 0.5 s apart |

## Buildings

$$\text{floors} = \max(\operatorname{round}(h / 3),\ 1)$$

$h$: height in metres; 3 m per floor. Floor area $A$: the source's; else footprint × floors (from the source, else from $h$); else the footprint.

## Degree of urbanisation

| Class | GHS-SMOD codes |
|---|---|
| 4 urban centre | 30 |
| 3 urban cluster | 23 (dense), 22 (semi-dense) |
| 2 suburban or peri-urban | 21 |
| 1 rural | 13 (rural cluster), 12 (low density), 11 (very low density) |
| 0 | water or no data |
