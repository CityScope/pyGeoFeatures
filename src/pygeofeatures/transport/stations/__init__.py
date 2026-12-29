"""Stations and stops with opening and closing dates.

Both sources return ``name``, ``mode`` (``rail``, ``metro``, ``tram``, ``bus``), ``start_date``, ``end_date``, ``start_precision``, ``end_precision``,
``bound``, ``source``, ``source_id``, ``disused`` and the point in EPSG:4326.

Modules:
    table: the columns shared by the sources.
    worldwide: Wikidata and OpenStreetMap.
"""

from .table import MODES
from .worldwide.osm import load_osm_stations
from .worldwide.wikidata import load_wikidata_stations

__all__ = ["MODES", "load_osm_stations", "load_wikidata_stations"]
