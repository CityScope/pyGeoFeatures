"""Earthquakes of the USGS ComCat catalogue (FDSN event service): https://earthquake.usgs.gov/fdsnws/event/1/."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import pandas as pd
import shapely

from ....cache import folder
from ....clients.http import cached
from ....osm.areas import as_area, bounds

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
#: most events of one answer
PAGE = 20000
COLUMNS = ("event_id", "time", "magnitude", "magnitude_type", "depth_km", "place", "event_type", "tsunami", "source", "source_id")


def earthquakes(area: Any, start: str = "1900-01-01", end: Optional[str] = None, min_magnitude: Optional[float] = None,
                cache_dir: Optional[Union[str, Path]] = None) -> gpd.GeoDataFrame:
    """The earthquakes with an epicentre in an area.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        start: First day, ISO 8601.
        end: Last moment, ISO 8601; None = today.
        min_magnitude: Smallest magnitude; None = all.
        cache_dir: Folder of the answers; None = the package cache.

    Returns:
        Points in EPSG:4326 with the columns of the schema (``depth_km`` in km).

    Raises:
        requests.RequestException: The service refuses or keeps failing.
    """
    west, south, east, north = bounds(area)
    params = {"format": "geojson", "starttime": start, "endtime": end or dt.date.today().isoformat(), "orderby": "time-asc",
              "minlatitude": south, "maxlatitude": north, "minlongitude": west, "maxlongitude": east, "limit": PAGE}
    if min_magnitude is not None:
        params["minmagnitude"] = min_magnitude
    cache = folder("usgs", cache_dir)
    found, offset = [], 1
    while True:
        query = {**params, "offset": offset}
        key = hashlib.sha1(json.dumps(query, sort_keys=True).encode()).hexdigest()[:20]
        page = json.loads(cached(URL, cache / f"{key}.json", query, expect=b"{").read_text(encoding="utf-8"))["features"]
        found += page
        if len(page) < PAGE:
            break
        offset += PAGE
    out = _table(found)
    if len(out) and not isinstance(area, (tuple, list)):
        out = out[out.intersects(as_area(area).union_all())].reset_index(drop=True)
    return out


def _table(features: list) -> gpd.GeoDataFrame:
    rows, points = [], []
    for feature in features:
        p, (lon, lat, depth) = feature["properties"], feature["geometry"]["coordinates"]
        time = None if p.get("time") is None else (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=p["time"])).isoformat(timespec="seconds") + "Z"
        rows.append((feature["id"], time, p.get("mag"), p.get("magType"), depth, p.get("place"), p.get("type"),
                     None if p.get("tsunami") is None else bool(p["tsunami"]), "usgs", feature["id"]))
        points.append(shapely.Point(lon, lat))
    table = pd.DataFrame(rows, columns=list(COLUMNS)).astype({"magnitude": "float64", "depth_km": "float64", "tsunami": "boolean"})
    return gpd.GeoDataFrame(table, geometry=points, crs=4326)
