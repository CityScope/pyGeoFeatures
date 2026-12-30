"""Schools and universities.

Modules:
    combined: several sources by priority.
    worldwide: OpenStreetMap and Overture.
    regions: official lists of countries.
"""

from .combined import load_schools
from .regions.spain.rcd import load as load_spain
from .worldwide.osm import load as load_osm
from .worldwide.overture import load as load_overture

__all__ = ["load_osm", "load_overture", "load_schools", "load_spain"]
