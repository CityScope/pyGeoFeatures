"""Schools and universities.

Modules:
    worldwide: OpenStreetMap.
    regions: official lists of countries.
"""

from .regions.spain.rcd import load as load_spain
from .worldwide.osm import load as load_osm

__all__ = ["load_osm", "load_spain"]
