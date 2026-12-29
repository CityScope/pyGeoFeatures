# Quickstart

```python
from pygeofeatures.osm import load_features, tag_columns

area = (-71.11, 42.36, -71.09, 42.37)          # west, south, east, north: Cambridge, Massachusetts
schools = load_features({"amenity": "school"}, area)
print(tag_columns(schools))
```
