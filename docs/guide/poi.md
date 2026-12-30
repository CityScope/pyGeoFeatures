# Points of interest

From OpenStreetMap; the source is chosen as in [OpenStreetMap](osm.md).

```python
from pygeofeatures import poi

area = (-71.11, 42.36, -71.09, 42.37)
schools = poi.schools(area)
dentists = poi.tag_query("amenity", "dentist")(area)
parks = poi.green_areas(area)
```

| Function | Returns |
|---|---|
| `schools`, `healthcare`, `pharmacies`, `groceries`, `shops`, `restaurants`, `libraries`, `gyms`, `cinemas`, `bus_stops` | features of a kind |
| `load_pois`, `tag_query` | features of any tags |
| `green_areas` | parks, gardens, forest and grass, merged and without slivers |
