"""OpenStreetMap: Geofabrik extracts, features by tag, relations and boundaries.

Modules:
    areas: the forms an area can take.
    extracts: the Geofabrik index, downloads, joining, the extract on disk that covers an area.
    geometry: geometries from nodes, ways and relations.
    reader: reads ``.osm.pbf`` files with DuckDB.
    overpass: query server, for very small areas only.
    source: chooses between a local extract, Overpass and a download.
    features: features by tag and administrative areas.
    relations: relations with their members in order.
    places: the boundary of a named place.
"""

from .areas import area_km2, as_area
from .extracts import download_geofabrik, fetch_extract, geofabrik_index, local_extract, merge_extracts
from .features import admin_boundary, load_features, tag_columns
from .geometry import AREA_KEYS
from .overpass import overpass_features
from .places import admin_polygon
from .reader import duckdb_connection, load_ways
from .relations import load_relations
from .source import OVERPASS_MAX_KM2, Source, choose_source

__all__ = [
    "AREA_KEYS",
    "OVERPASS_MAX_KM2",
    "Source",
    "admin_boundary",
    "admin_polygon",
    "area_km2",
    "as_area",
    "choose_source",
    "download_geofabrik",
    "duckdb_connection",
    "fetch_extract",
    "geofabrik_index",
    "load_features",
    "load_relations",
    "load_ways",
    "local_extract",
    "merge_extracts",
    "overpass_features",
    "tag_columns",
]
