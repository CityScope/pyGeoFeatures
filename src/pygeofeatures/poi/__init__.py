"""Points of interest and green areas.

Modules:
    worldwide: OpenStreetMap.
"""

from .worldwide.osm import bus_stops, cinemas, green_areas, groceries, gyms, healthcare, libraries, load_pois, pharmacies, restaurants, schools, shops, tag_query

__all__ = ["bus_stops", "cinemas", "green_areas", "groceries", "gyms", "healthcare", "libraries", "load_pois", "pharmacies", "restaurants", "schools", "shops", "tag_query"]
