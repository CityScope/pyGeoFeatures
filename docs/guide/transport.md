# Streets and tracks

From OpenStreetMap extracts. Stations and opening dates: [Opening dates](opening_dates.md).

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
