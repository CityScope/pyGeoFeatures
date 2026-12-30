# Points of interest

The named queries read OpenStreetMap. The source is chosen as in [OpenStreetMap](osm.md).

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

## Several sources

```python
places = poi.load_places(area, ["school", "pharmacy"])   # `category`, `source`
green = poi.load_green_areas(area)                        # polygons as mapped
```

The categories are `school`, `healthcare`, `pharmacy`, `grocery`, `shop`, `restaurant`, `library`, `gym`, `cinema`, `bus_stop`. One element has one category. [Order and rules](priority.md). Overture source: [Overture Maps](overture.md).
