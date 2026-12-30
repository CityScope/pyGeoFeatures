"""Geographic features (OpenStreetMap and other sources) with a common schema.

Modules:
    osm: OpenStreetMap extracts, features by tag, relations, boundaries.
    clients: clients of data services.
    poi: points of interest and green areas.
    education: schools and universities.
    hazards: earthquakes.
    transport: stations, stops, lines and roads; opening dates.
    schema: field definitions and table validation.
    cache: cache folders.
"""

from . import cache, clients, education, hazards, osm, poi, schema, transport
from .transport import existed, opening_dates

__all__ = ["cache", "clients", "education", "existed", "hazards", "opening_dates", "osm", "poi", "schema", "transport"]
__version__ = "0.1.0"
