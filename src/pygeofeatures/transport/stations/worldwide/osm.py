"""Stations and stops of an area from OpenStreetMap, with the dates in their tags."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Optional, Union

import geopandas as gpd
import shapely

from ....osm import load_features
from ...osm_tags import PREFIXES, osm_dates
from ..table import MODES, station_table

_KEYS = {"railway": ["station", "halt", "tram_stop"], "highway": ["bus_stop"], "amenity": ["bus_station"]}


def load_osm_stations(area: Any, modes: Iterable[str] = MODES, pbf: Union[str, Path, None] = None, output_folder: Optional[str] = None) -> gpd.GeoDataFrame:
    """The stations and stops of an area, also the disused and abandoned ones.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        modes: Any of ``rail``, ``metro``, ``tram``, ``bus``.
        pbf: See `pygeofeatures.osm.load_features`.
        output_folder: See `pygeofeatures.osm.load_features`.

    Returns:
        The station table (`pygeofeatures.transport.stations`); ``source_id`` is ``<type>/<id>``. A station of two modes has a row for each.
    """
    groups = [{prefix + key: values} for prefix in ("", *PREFIXES) for key, values in _KEYS.items()]
    found = load_features(groups, area, pbf, output_folder=output_folder)
    rows, wanted = [], set(modes)
    for kind, osm_id, text, geometry in found.select("osm_type", "osm_id", "tags", "geometry").iter_rows():
        tags = json.loads(text)
        point = shapely.from_wkb(geometry)
        if point.geom_type != "Point":
            point = point.representative_point()
        disused = not any(tags.get(key) in values for key, values in _KEYS.items())
        row = {"name": tags.get("name"), "source_id": f"{kind}/{osm_id}", "disused": disused, "geometry": point, **osm_dates(tags)}
        rows += [{**row, "mode": mode} for mode in _modes(tags) if mode in wanted]
    return station_table(rows, area)


def _modes(tags: dict) -> list[str]:
    """Modes of a station or stop."""
    plain = {k.removeprefix("disused:").removeprefix("abandoned:"): v for k, v in tags.items()}
    if plain.get("highway") == "bus_stop" or plain.get("amenity") == "bus_station":
        return ["bus"]
    if plain.get("railway") == "tram_stop":
        return ["tram"]
    kind = plain.get("station")
    out = []
    if kind == "subway" or plain.get("subway") == "yes":
        out.append("metro")
    if kind == "light_rail" or "yes" in (plain.get("tram"), plain.get("light_rail")):
        out.append("tram")
    if not out or plain.get("train") == "yes":
        out.append("rail")
    return out
