# Streets, tracks, stops and lines

From OpenStreetMap extracts and [Overture](overture.md). Stations and opening dates: [Opening dates](opening_dates.md).

```python
from pygeofeatures.transport.railways.worldwide.osm.loader import load_railways
from pygeofeatures.transport.streets.worldwide.osm.loader import load

streets = load("region.osm.pbf", bbox=(-71.11, 42.36, -71.09, 42.37))
tracks = load_railways("region.osm.pbf")
```

| Function | Returns |
|---|---|
| streets `load`, `to_cells` | streets of an extract, per H3 cell |
| `load_railways`, `download_railways` | rail, metro and tram tracks |
| `services_on_tracks` | services placed on the tracks |

## Several sources

```python
from pygeofeatures.transport.railways import load_tracks
from pygeofeatures.transport.roads import load_roads
from pygeofeatures.transport.stations import load_stations, load_stops
from pygeofeatures.transport.streets import load_streets

area = (-71.11, 42.36, -71.09, 42.37)
streets = load_streets(area)
```

[Order and rules](priority.md). Transit lines come only from OpenStreetMap.

## Stops and lines

```python
from pygeofeatures.transport.stations import load_osm_stops
from pygeofeatures.transport.transit_lines import OsmData, load_bus_lines

stations = load_osm_stops("region.osm.pbf")
stops, calls = load_bus_lines("region.osm.pbf")
routes = OsmData("region.osm.pbf", bbox=(42.36, -71.11, 42.37, -71.09)).routes
```

| Function | Returns |
|---|---|
| `load_osm_stops`, `download_osm_stops` | stations and stops with name, mode, ref, operator, network |
| `load_bus_lines` | bus stops and the lines that call at them |
| `OsmData` | route relations, stations, bus stops and places of a box (south, west, north, east) |
