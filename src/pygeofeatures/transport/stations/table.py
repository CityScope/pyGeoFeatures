"""The columns of a table of stations."""
from __future__ import annotations

from typing import Any

import geopandas as gpd
import shapely

from ...osm import as_area
from ..dates import PRECISIONS

MODES = ("rail", "metro", "tram", "bus")
COLUMNS = ("name", "mode", "start_date", "end_date", "start_precision", "end_precision", "bound", "source", "source_id", "disused")


def station_table(rows: list[dict], area: Any) -> gpd.GeoDataFrame:
    """The rows as a GeoDataFrame, clipped to the area.

    Args:
        rows: One mapping per station with `COLUMNS` (precisions are filled in) and ``geometry``.
        area: Any form of an area; a ``(west, south, east, north)`` box does not clip.

    Returns:
        `COLUMNS` and ``geometry`` (EPSG:4326).
    """
    for row in rows:
        for end in ("start", "end"):
            row[f"{end}_precision"] = PRECISIONS.get(len(row[f"{end}_date"] or ""))
    data = {c: gpd.pd.Series([r[c] for r in rows], dtype=bool if c == "disused" else object) for c in COLUMNS}
    table = gpd.GeoDataFrame(data, geometry=gpd.GeoSeries([r["geometry"] for r in rows], crs=4326))
    if area is not None and not isinstance(area, (tuple, list)) and len(table):
        shape = as_area(area).union_all()
        shapely.prepare(shape)
        table = table[shapely.intersects(shape, table.geometry.values)].reset_index(drop=True)
    return table
