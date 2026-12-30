"""Stations and stops, with opening and closing dates.

`load_osm_stations` and `load_wikidata_stations` return ``name``, ``mode`` (``rail``, ``metro``, ``tram``, ``bus``), ``start_date``, ``end_date``, ``start_precision``, ``end_precision``,
``bound``, ``source``, ``source_id``, ``disused`` and the point in EPSG:4326.
`load_osm_stops` returns every station and stop of an OpenStreetMap extract, without dates.

Modules:
    table: the columns shared by the sources.
    combined: several sources by priority.
    worldwide: Wikidata, OpenStreetMap and Overture.
"""

from .combined import load_stations, load_stops
from .table import MODES
from .worldwide.osm import STOP_MODES, download_osm_stops, load_osm_stations, load_osm_stops, station_mode
from .worldwide.overture import load_overture_stations, load_overture_stops
from .worldwide.wikidata import load_wikidata_stations

__all__ = ["MODES", "STOP_MODES", "download_osm_stops", "load_osm_stations", "load_osm_stops", "load_overture_stations", "load_overture_stops", "load_stations", "load_stops", "load_wikidata_stations", "station_mode"]
