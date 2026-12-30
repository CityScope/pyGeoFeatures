"""Streets and paths of Overture Maps."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import pandas as pd

from ..... import overture
from ....overture_segments import highway_of
from ..osm.loader import HIGHWAYS


def load_lines(aoi: Any, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """The streets and paths that touch an area (motorways left out).

    Args:
        aoi: Any form of an area.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        ``highway``, ``name`` and lines (EPSG:4326).
    """
    t = overture.load("segment", aoi, cache_dir=cache_dir, release=release)
    t = t[t["subtype"] == "road"]
    highway = pd.Series([highway_of(c, s, f) for c, s, f in zip(t["class"], t["subclass"], t["road_flags"])], index=t.index, dtype=object)
    keep = highway.isin(HIGHWAYS)
    return gpd.GeoDataFrame({"highway": highway[keep].to_list(), "name": t.loc[keep, "name"].to_list()}, geometry=t.geometry[keep].to_numpy(), crs=4326)
