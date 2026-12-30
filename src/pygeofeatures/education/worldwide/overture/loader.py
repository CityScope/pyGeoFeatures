"""Schools and universities of Overture Maps: the school grounds of ``land_use`` and the places that are not on them.

Overture gives no ownership and no number of students.
"""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import pandas as pd

from .... import overture
from ....priority import combine
from ...columns import COLUMNS, LEVELS, typed

#: level of a class of ``land_use``; a school has none
_AREAS = {"kindergarten": "early", "school": None, "college": "other_tertiary", "university": "university"}
#: level of a place by its category
_PLACES = {"preschool": "early", "elementary_school": "primary", "middle_school": "secondary", "high_school": "secondary", "college_university": "university",
           "school": None, "public_school": None, "private_school": None, "religious_school": None}
#: distance within which a place and school grounds of the same level are one centre, in metres
SAME_M = 20.0


def _rows(table: gpd.GeoDataFrame, levels: pd.Series) -> gpd.GeoDataFrame:
    """The education schema of Overture rows."""
    rows = []
    for ident, record, name, level in zip(table["id"], table["record_id"], table["name"], levels):
        element, number = overture.osm_element(record)
        level = level if isinstance(level, str) else None
        rows.append({"osm_type": element, "osm_id": number, "name": name, "ownership": None, "students": None, "source": "overture", "source_id": ident,
                     **{f"level_{x}": (x == level) if level else None for x in LEVELS}, "_level": level or "school"})
    data = typed(pd.DataFrame(rows, columns=["osm_type", "osm_id", *COLUMNS, "_level"])).astype({"osm_id": "Int64"})
    return gpd.GeoDataFrame(data, geometry=table.geometry.to_numpy(), crs=4326)


def load(area: Any, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """The education centres of an area.

    Args:
        area: Any form of an area.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        The columns of the OpenStreetMap source (EPSG:4326); areas and points.
    """
    grounds = overture.load("land_use", area, cache_dir=cache_dir, release=release)
    grounds = grounds[grounds["class"].isin(_AREAS)]
    places = overture.load("place", area, cache_dir=cache_dir, release=release)
    key = places["category_primary"].where(places["category_primary"].isin(_PLACES), places["category"])
    places = places[key.isin(_PLACES) & (places["operating_status"] != "permanently_closed")]
    out = combine({"areas": _rows(grounds, grounds["class"].map(_AREAS)), "places": _rows(places, key[places.index].map(_PLACES))}, SAME_M, "distance",
                  category="_level", source_column="_part", skip_errors=False)
    out.attrs = {}
    table = typed(out.reindex(columns=["osm_type", "osm_id", *COLUMNS]))
    return gpd.GeoDataFrame(table, geometry=out.geometry, crs=4326)
