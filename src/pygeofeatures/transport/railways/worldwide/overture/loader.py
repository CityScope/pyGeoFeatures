"""Tracks of Overture Maps with the columns of the OpenStreetMap tracks. Overture does not mark sidings, so ``service`` is null."""
from __future__ import annotations

from typing import Any, Iterable, Optional

import polars as pl
import shapely
from pyproj import Geod

from ..... import overture
from ....overture_segments import flag_values, stretches
from ..osm.loader import RAILWAY_KINDS, SCHEMA

_GEOD = Geod(ellps="WGS84")
_OUT_OF_USE = {"is_abandoned", "is_disused", "is_under_construction"}


def load_railways(aoi: Any, kinds: Iterable[str] = RAILWAY_KINDS, cache_dir: Optional[str] = None, release: Optional[str] = None) -> pl.DataFrame:
    """The tracks in use that touch an area.

    A segment is cut where a tunnel or bridge starts and ends.

    Args:
        aoi: Any form of an area.
        kinds: ``railway`` values to read.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        A DataFrame with the columns of the OpenStreetMap tracks; ``way_id`` is the OSM way of the record, null for another dataset.
    """
    t = overture.load("segment", aoi, cache_dir=cache_dir, release=release)
    t = t[t["subtype"] == "rail"]
    rows, kinds = [], set(kinds)
    for cls, name, record, flags, line in zip(t["class"], t["name"], t["record_id"], t["rail_flags"], t.geometry):
        kind = "rail" if cls == "standard_gauge" else cls
        if kind not in kinds or flag_values(flags) & _OUT_OF_USE:
            continue
        element, number = overture.osm_element(record)
        for piece, on in stretches(line, flags, ("is_tunnel", "is_bridge")):
            alignment = "underground" if "is_tunnel" in on else "bridge" if "is_bridge" in on else "overground"
            rows.append((number if element == "way" else None, kind, alignment, name, None, _GEOD.geometry_length(piece), shapely.to_wkb(piece)))
    return pl.DataFrame(rows, schema=SCHEMA, orient="row")
