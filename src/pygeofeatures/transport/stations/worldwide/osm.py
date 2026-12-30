"""Stations and stops from OpenStreetMap.

`load_osm_stations` gives the station table with the dates in the tags; `load_osm_stops` gives every station and stop of an extract with its name, reference, operator and network (pyosmium, the ``osm`` extra).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Optional, Union

import geopandas as gpd
import pandas as pd
import shapely

from ....osm import download_geofabrik, load_features
from ...osm_tags import PREFIXES, osm_dates
from ..table import MODES, station_table

STATION_KEYS = {"railway": ["station", "halt", "tram_stop"], "highway": ["bus_stop"], "amenity": ["bus_station"]}
#: modes of `load_osm_stops`, the heaviest first
STOP_MODES = ("rail", "metro", "light_rail", "tram", "ferry", "bus")
COLUMNS = ["osm_id", "osm_type", "mode", "kind", "name", "ref", "operator", "network", "lat", "lon"]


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
    groups = [{prefix + key: values} for prefix in ("", *PREFIXES) for key, values in STATION_KEYS.items()]
    found = load_features(groups, area, pbf, output_folder=output_folder)
    rows, wanted = [], set(modes)
    for kind, osm_id, text, geometry in found.select("osm_type", "osm_id", "tags", "geometry").iter_rows():
        tags = json.loads(text)
        point = shapely.from_wkb(geometry)
        if point.geom_type != "Point":
            point = point.representative_point()
        disused = not any(tags.get(key) in values for key, values in STATION_KEYS.items())
        row = {"name": tags.get("name"), "source_id": f"{kind}/{osm_id}", "disused": disused, "geometry": point, **osm_dates(tags)}
        rows += [{**row, "mode": mode} for mode in station_modes(tags) if mode in wanted]
    return station_table(rows, area)


def station_modes(tags: dict) -> list[str]:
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


def _paths(extracts) -> list:
    return [str(extracts)] if isinstance(extracts, str) or hasattr(extracts, "__fspath__") else [str(p) for p in extracts]


def station_mode(tags: dict) -> Optional[str]:
    """The mode of a station or stop from its tags (one of ``STOP_MODES``); None for anything else and for stations out of use.

    Args:
        tags: ``get(key)`` gives the value of a tag or None.
    """
    rail, pt = tags.get("railway"), tags.get("public_transport")
    if rail in ("station", "halt"):
        kind = tags.get("station")
        if kind == "subway" or (kind is None and tags.get("subway") == "yes" and tags.get("train") != "yes"):
            return "metro"
        if kind == "light_rail" or (kind is None and tags.get("light_rail") == "yes" and tags.get("train") != "yes"):
            return "light_rail"
        return None if kind in ("funicular", "miniature") else "rail"
    if rail == "tram_stop":
        return "tram"
    if tags.get("amenity") == "ferry_terminal":
        return "ferry"
    if tags.get("highway") == "bus_stop" or tags.get("amenity") == "bus_station" or (pt == "platform" and tags.get("bus") == "yes"):
        return "bus"
    if pt == "station":
        for key, mode in (("train", "rail"), ("subway", "metro"), ("light_rail", "light_rail"), ("tram", "tram")):
            if tags.get(key) == "yes":
                return mode
    return None


def load_osm_stops(extracts: Union[str, Iterable], aoi: Optional[gpd.GeoDataFrame] = None, modes: Iterable[str] = STOP_MODES) -> gpd.GeoDataFrame:
    """The stations and stops of one or several extracts, one row per OSM object.

    A station drawn as an area is a row at the centre of its outline. A large station may appear more than once: as the node of the station, as its building and as the platforms of its trams.

    Args:
        extracts: ``.osm.pbf`` file, or several (an object that two of them hold counts once).
        aoi: Keep those inside this area; None = the whole file.
        modes: Modes to keep (``STOP_MODES``).

    Returns:
        ``COLUMNS`` (``kind``: the value of the tag that makes it a station) and the point ``geometry`` (EPSG:4326).
    """
    import osmium

    wanted, rows = set(modes), {}
    keys = osmium.filter.KeyFilter("railway", "public_transport", "highway", "amenity")
    for f in _paths(extracts):
        for o in osmium.FileProcessor(f, osmium.osm.NODE).with_filter(keys):
            mode = station_mode(o.tags)
            if mode in wanted:
                rows[("node", o.id)] = _row(o, "node", mode, o.location.lat, o.location.lon)
        areas = {}
        for o in osmium.FileProcessor(f, osmium.osm.WAY).with_filter(keys):
            mode = station_mode(o.tags)
            if mode in wanted:
                areas[o.id] = (_row(o, "way", mode, None, None), [n.ref for n in o.nodes])
        if areas:
            need = {n for _, nodes in areas.values() for n in nodes}
            at = {o.id: (o.location.lat, o.location.lon) for o in osmium.FileProcessor(f, osmium.osm.NODE).with_filter(osmium.filter.IdFilter(need))}
            for i, (row, nodes) in areas.items():
                xy = [at[n] for n in dict.fromkeys(nodes) if n in at]
                if xy:
                    row["lat"], row["lon"] = ((min(v) + max(v)) / 2 for v in zip(*xy))
                    rows[("way", i)] = row
    t = pd.DataFrame(list(rows.values()), columns=COLUMNS)
    g = gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t["lon"], t["lat"]), crs=4326)
    if aoi is not None and len(g):
        area = aoi.to_crs(4326).union_all()
        shapely.prepare(area)
        g = g[shapely.contains_xy(area, g["lon"].to_numpy(float), g["lat"].to_numpy(float))].reset_index(drop=True)
    return g


def _row(o, osm_type: str, mode: str, lat, lon) -> dict:
    t = o.tags
    kind = next((t.get(k) for k in ("railway", "amenity", "highway", "public_transport") if t.get(k)), "")
    return {"osm_id": o.id, "osm_type": osm_type, "mode": mode, "kind": kind, **{k: t.get(k, "") for k in ("name", "ref", "operator", "network")}, "lat": lat, "lon": lon}


def download_osm_stops(aoi: gpd.GeoDataFrame, output_folder: Optional[str] = None, modes: Iterable[str] = STOP_MODES) -> gpd.GeoDataFrame:
    """`load_osm_stops` of the smallest Geofabrik extract that covers ``aoi``, downloaded when it is not in the folder yet (default: the ``osm`` folder of the shared cache).

    Args:
        aoi: The area.
        output_folder: Where the extract is kept.
        modes: Modes to keep.

    Returns:
        As `load_osm_stops`.
    """
    return load_osm_stops(download_geofabrik(aoi, output_folder), aoi, modes)
