"""Points of interest and green areas.

Modules:
    combined: several sources by priority.
    worldwide: OpenStreetMap and Overture.
"""

from .combined import load_green_areas, load_places
from .worldwide.osm import bus_stops, cinemas, green_areas, groceries, gyms, healthcare, libraries, load_pois, pharmacies, restaurants, schools, shops, tag_query

__all__ = ["bus_stops", "cinemas", "green_areas", "groceries", "gyms", "healthcare", "libraries", "load_green_areas", "load_places", "load_pois", "pharmacies", "restaurants", "schools", "shops", "tag_query"]
