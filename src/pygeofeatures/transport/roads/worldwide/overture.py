"""Roads of an area from Overture Maps, with the columns of the OpenStreetMap roads. Overture gives no opening dates."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import pandas as pd

from .... import overture
from ...overture_segments import flag_values, highway_of
from .osm import COLUMNS, HIGHWAYS


def load_overture_roads(area: Any, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """All the roads of an area.

    Args:
        area: Any form of an area.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        The columns of ``load_osm_roads``; dates and ``bound`` are None, ``source`` is ``overture``.
    """
    t = overture.load("segment", area, cache_dir=cache_dir, release=release)
    t = t[t["subtype"] == "road"]
    rows, geometry = [], []
    for ident, name, cls, sub, flags, record, line in zip(t["id"], t["name"], t["class"], t["subclass"], t["road_flags"], t["record_id"], t.geometry):
        highway, on = highway_of(cls, sub, flags), flag_values(flags)
        if highway not in HIGHWAYS or "is_under_construction" in on:
            continue
        element, number = overture.osm_element(record)
        rows.append({"name": name, "highway": highway, "start_date": None, "end_date": None, "bound": None, "source": "overture",
                     "source_id": f"{element}/{number}" if element else ident, "disused": "is_abandoned" in on})
        geometry.append(line)
    data = {c: pd.Series([r[c] for r in rows], dtype=bool if c == "disused" else object) for c in COLUMNS}
    return gpd.GeoDataFrame(data, geometry=gpd.GeoSeries(geometry, crs=4326))
