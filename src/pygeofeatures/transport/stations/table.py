"""The columns of a table of stations."""
from __future__ import annotations

from typing import Any

import geopandas as gpd
import shapely

from ...osm import as_area
from ..dates import PRECISIONS, earliest
from ..names import similar_names

MODES = ("rail", "metro", "tram", "bus")
COLUMNS = ("name", "mode", "start_date", "end_date", "start_precision", "end_precision", "bound", "source", "source_id", "disused", "rebuilt")
#: largest distance between a station and its predecessor, in metres
PREDECESSOR_M = 300.0
#: most years between the closing of a predecessor and the opening of its replacement
REPLACEMENT_YEARS = 2


def station_table(rows: list[dict], area: Any) -> gpd.GeoDataFrame:
    """The rows as a GeoDataFrame, clipped to the area.

    Args:
        rows: One mapping per station with `COLUMNS` (precisions are filled in) and ``geometry``.
        area: Any form of an area; a ``(west, south, east, north)`` box does not clip.

    Returns:
        `COLUMNS` and ``geometry`` (EPSG:4326).
    """
    _inherit(rows)
    for row in rows:
        for end in ("start", "end"):
            row[f"{end}_precision"] = PRECISIONS.get(len(row[f"{end}_date"] or ""))
    data = {c: gpd.pd.Series([r.get(c) for r in rows], dtype=bool if c == "disused" else object) for c in COLUMNS}
    table = gpd.GeoDataFrame(data, geometry=gpd.GeoSeries([r["geometry"] for r in rows], crs=4326))
    if area is not None and not isinstance(area, (tuple, list)) and len(table):
        shape = as_area(area).union_all()
        shapely.prepare(shape)
        table = table[shapely.intersects(shape, table.geometry.values)].reset_index(drop=True)
    return table


def _inherit(rows: list[dict]) -> None:
    """Gives every rail, metro and tram station the earliest date of its namesakes of the same mode within `PREDECESSOR_M`.

    A date after the closing of an undated predecessor is one of a rebuild: it moves to ``rebuilt``.
    """
    index = [i for i, r in enumerate(rows) if r["mode"] != "bus" and isinstance(r.get("name"), str)]
    if len(index) < 2:
        return
    points = gpd.GeoSeries([rows[i]["geometry"] for i in index], crs=4326)
    metric = points.to_crs(points.estimate_utm_crs()).values
    left, right = shapely.STRtree(metric).query(metric, predicate="dwithin", distance=PREDECESSOR_M)
    near: dict[int, list] = {}
    for a, b in zip(left, right):
        a, b = index[a], index[b]
        if rows[a]["mode"] == rows[b]["mode"] and similar_names(rows[a]["name"], rows[b]["name"]):
            near.setdefault(a, []).append(rows[b])
    updates = {}
    for i, group in near.items():
        own = rows[i]
        if len(group) < 2 or own["end_date"]:
            continue
        starts = [r["start_date"] for r in group]
        closed = [r["end_date"] for r in group if r["end_date"] and not r["start_date"]]
        rebuilt = [r.get("rebuilt") for r in group]
        # a replacement opens right after the closing
        rebuilt += [s for s in starts if s and any(0 <= int(s[:4]) - int(end[:4]) <= REPLACEMENT_YEARS for end in closed)]
        best = earliest(starts, rebuilt)
        known = [r for r in rebuilt if r]
        if best is not None:
            updates[i] = {"start_date": starts[best], "bound": group[best]["bound"], "source": group[best]["source"], "rebuilt": None}
        elif known:
            updates[i] = {"start_date": None, "bound": None, "rebuilt": min(known)}
    for i, values in updates.items():
        rows[i] = {**rows[i], **values}
