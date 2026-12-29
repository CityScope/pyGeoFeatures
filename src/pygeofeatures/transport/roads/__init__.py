"""Roads with opening dates.

Modules:
    worldwide: OpenStreetMap.
"""

from .worldwide.osm import load_osm_roads

__all__ = ["load_osm_roads"]
