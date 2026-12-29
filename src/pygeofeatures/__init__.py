"""Geographic features (OpenStreetMap and other sources) with a common schema.

Modules:
    osm: OpenStreetMap extracts, features by tag, relations, boundaries.
    clients: clients of data services.
    transport: stations, stops and roads with opening dates.
    schema: field definitions and table validation.
    cache: cache folders.
"""

from . import cache, clients, osm, schema, transport
from .transport import existed, opening_dates

__all__ = ["cache", "clients", "existed", "opening_dates", "osm", "schema", "transport"]
__version__ = "0.1.0"
