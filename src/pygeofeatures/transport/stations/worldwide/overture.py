"""Stations and stops of Overture Maps (``infrastructure``), read with the tag rules of OpenStreetMap. Overture gives no opening dates."""
from __future__ import annotations

from typing import Any, Iterable, Optional

import geopandas as gpd
import pandas as pd

from .... import overture
from ..table import MODES, station_table
from .osm import COLUMNS, STATION_KEYS, STOP_MODES, station_mode, station_modes

#: tags that a class stands for
_TAGS = {"bus_stop": {"highway": "bus_stop"}, "bus_station": {"amenity": "bus_station"}, "railway_station": {"railway": "station"},
         "railway_halt": {"railway": "halt"}, "subway_station": {"railway": "station", "station": "subway"}, "tram_stop": {"railway": "tram_stop"},
         "ferry_terminal": {"amenity": "ferry_terminal"}}


def _transit(area: Any, cache_dir: Optional[str], release: Optional[str]):
    """``(id, record, tags, name, point)`` of the transit features."""
    t = overture.load("infrastructure", area, cache_dir=cache_dir, release=release)
    t = t[t["subtype"] == "transit"]
    for ident, record, cls, source_tags, name, geometry in zip(t["id"], t["record_id"], t["class"], t["source_tags"], t["name"], t.geometry):
        point = geometry if geometry.geom_type == "Point" else geometry.representative_point()
        yield ident, record, {**_TAGS.get(cls, {}), **source_tags}, name, point


def load_overture_stations(area: Any, modes: Iterable[str] = MODES, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """The stations and stops of an area.

    Args:
        area: Any form of an area.
        modes: Any of ``rail``, ``metro``, ``tram``, ``bus``.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        The station table (`pygeofeatures.transport.stations`) without dates; a station of two modes has a row for each.
    """
    rows, wanted = [], set(modes)
    for ident, record, tags, name, point in _transit(area, cache_dir, release):
        if not any(tags.get(key) in values for key, values in STATION_KEYS.items()):
            continue
        element, number = overture.osm_element(record)
        row = {"name": name, "source_id": f"{element}/{number}" if element else ident, "disused": False, "geometry": point,
               "start_date": None, "end_date": None, "bound": None, "source": "overture"}
        rows += [{**row, "mode": mode} for mode in station_modes(tags) if mode in wanted]
    return station_table(rows, area)


def load_overture_stops(area: Any, modes: Iterable[str] = STOP_MODES, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """Every station and stop of an area, with the columns of ``load_osm_stops``.

    Args:
        area: Any form of an area.
        modes: Modes to keep (``STOP_MODES``).
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        ``osm_id``, ``osm_type`` (null for another dataset), ``mode``, ``kind``, ``name``, ``ref``, ``operator``, ``network``, ``lat``, ``lon`` and points.
    """
    rows, wanted = [], set(modes)
    for _, record, tags, name, point in _transit(area, cache_dir, release):
        mode = station_mode(tags)
        if mode not in wanted:
            continue
        element, number = overture.osm_element(record)
        kind = next((tags[k] for k in ("railway", "amenity", "highway", "public_transport") if tags.get(k)), "")
        rows.append({"osm_id": number, "osm_type": element, "mode": mode, "kind": kind, "name": name or tags.get("name", ""),
                     **{k: tags.get(k, "") for k in ("ref", "operator", "network")}, "lat": point.y, "lon": point.x})
    t = pd.DataFrame(rows, columns=COLUMNS).astype({"osm_id": "Int64"})
    return gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t["lon"], t["lat"]), crs=4326)
