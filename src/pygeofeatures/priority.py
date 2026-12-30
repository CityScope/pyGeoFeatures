"""Join sources of the same features by an order of priority and a buffer.

The first source is kept whole. An element of a later source is added only where the better sources have nothing within the buffer:

* ``"touch"`` (polygons such as buildings): added when it does not touch any better element plus the buffer;
* ``"clip"`` (polygons that fill the land): the part outside the better elements plus the buffer is added;
* ``"length"`` (lines): added when at least ``min_outside`` of its length is outside the buffer. A new line touches the network it joins, so
  the rule of the polygons would refuse it;
* ``"distance"`` (points): added when no better element of the same category is within the buffer.
"""
from __future__ import annotations

import logging
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

logger = logging.getLogger(__name__)

RULES = ("touch", "clip", "length", "distance")
Source = Union[gpd.GeoDataFrame, Callable[[], gpd.GeoDataFrame]]


def local_crs(frames: Sequence[gpd.GeoDataFrame]) -> str:
    """Equal-area projection in metres centred on the tables.

    Args:
        frames: Tables with a coordinate system.

    Returns:
        PROJ text.
    """
    boxes = np.array([f.to_crs(4326).total_bounds for f in frames if len(f)])
    if not len(boxes):
        return "EPSG:6933"
    x = (boxes[:, 0].min() + boxes[:, 2].max()) / 2
    y = (boxes[:, 1].min() + boxes[:, 3].max()) / 2
    return f"+proj=laea +lat_0={y} +lon_0={x} +datum=WGS84 +units=m"


def _near(new: np.ndarray, better: np.ndarray, buffer_m: float) -> Tuple[np.ndarray, np.ndarray]:
    """Pairs (position in ``new``, position in ``better``) at ``buffer_m`` or less; touching pairs when it is 0."""
    tree = shapely.STRtree(better)
    if buffer_m > 0:
        return tuple(tree.query(new, predicate="dwithin", distance=buffer_m))
    return tuple(tree.query(new, predicate="intersects"))


def _covers(better: np.ndarray, buffer_m: float) -> np.ndarray:
    """The better elements with their buffer."""
    return shapely.buffer(better, buffer_m, quad_segs=4) if buffer_m > 0 else better


def _outside(new: np.ndarray, better: np.ndarray, buffer_m: float) -> np.ndarray:
    """The part of each new element outside the better ones plus the buffer."""
    i, j = _near(new, better, buffer_m)
    out = new.copy()
    if len(i):
        order = np.argsort(i, kind="stable")
        i, j = i[order], j[order]
        rows, start = np.unique(i, return_index=True)
        cover = _covers(better, buffer_m)
        for row, group in zip(rows, np.split(j, start[1:])):
            out[row] = shapely.difference(new[row], shapely.union_all(cover[group]))
    return out


def select(new: gpd.GeoSeries, better: gpd.GeoSeries, buffer_m: float, rule: str = "touch", min_outside: float = 0.5,
           new_category: Optional[pd.Series] = None, better_category: Optional[pd.Series] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Which elements of a source are added to better ones.

    Args:
        new: Geometries of the source, in metres.
        better: Geometries already kept, in the same coordinate system.
        buffer_m: Buffer around the better ones, in metres.
        rule: One of :data:`RULES`.
        min_outside: With ``"length"``, smallest share of the length outside the buffer.
        new_category: With ``"distance"``, category of each new point.
        better_category: Category of each better element.

    Returns:
        A mask of the new elements added, and their geometries (cut with ``"clip"``).

    Raises:
        ValueError: Unknown rule or negative buffer.
    """
    if rule not in RULES:
        raise ValueError(f"rule must be one of {RULES}, got {rule!r}")
    if buffer_m < 0:
        raise ValueError(f"buffer_m must not be negative, got {buffer_m}")
    a, b = new.to_numpy(), better.to_numpy()
    keep = np.ones(len(a), bool)
    if not len(a) or not len(b):
        return keep, a
    if rule == "clip":
        cut = _outside(a, b, buffer_m)
        cut = np.array([_polygons(g) for g in cut], dtype=object)
        return np.array([g is not None for g in cut]), cut
    if rule == "length":
        length = shapely.length(a)
        share = np.divide(shapely.length(_outside(a, b, buffer_m)), length, out=np.zeros(len(a)), where=length > 0)
        return share >= min_outside, a
    i, j = _near(a, b, buffer_m)
    if rule == "distance" and new_category is not None and better_category is not None:
        same = new_category.to_numpy(object)[i] == better_category.to_numpy(object)[j]
        i = i[same]
    keep[i] = False
    return keep, a


def _polygons(g: shapely.Geometry, min_area_m2: float = 1e-3) -> Optional[shapely.Geometry]:
    """The polygons of a geometry, ``None`` when there are none."""
    parts = [p for p in shapely.get_parts(shapely.get_parts(g)) if p.geom_type == "Polygon" and p.area > min_area_m2]
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else shapely.MultiPolygon(parts)


def combine(sources: Mapping[str, Source], buffer_m: float, rule: str = "touch", min_outside: float = 0.5, category: Optional[str] = None,
            source_column: str = "source", skip_errors: bool = True) -> gpd.GeoDataFrame:
    """One table from several sources, best first.

    Args:
        sources: ``{name: table}`` in order of priority. A table can be a function without arguments that returns it.
        buffer_m: Buffer around the better elements, in metres.
        rule: One of :data:`RULES`.
        min_outside: With ``"length"``, smallest share of the length outside the buffer.
        category: With ``"distance"``, column with the category; only points of the same one exclude each other.
        source_column: Column that gets the name of the source.
        skip_errors: Go on without a source that fails, with a warning; ``False`` raises its error.

    Returns:
        The elements kept, EPSG:4326, best source first. ``attrs["sources"]`` holds, per source, the elements read and added or the error.
    """
    report: Dict[str, Dict[str, object]] = {}
    tables: List[Tuple[str, gpd.GeoDataFrame]] = []
    for name, source in sources.items():
        try:
            table = source() if callable(source) else source
        except Exception as exc:  # noqa: BLE001 -- a source that is down must not lose the others
            if not skip_errors:
                raise
            logger.warning("source %s not used: %s: %s", name, type(exc).__name__, str(exc)[:200])
            report[name] = {"read": 0, "added": 0, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            continue
        table = table[table.geometry.notna() & ~table.geometry.is_empty]
        report[name] = {"read": len(table), "added": 0}
        if len(table):
            tables.append((name, table.reset_index(drop=True)))
    crs = local_crs([t for _, t in tables])
    kept: List[gpd.GeoDataFrame] = []
    for name, table in tables:
        t = table.to_crs(crs)
        if kept:
            better = gpd.GeoSeries(pd.concat([k.geometry for k in kept], ignore_index=True), crs=crs)
            cats = pd.concat([k[category] for k in kept], ignore_index=True) if category else None
            keep, geometry = select(t.geometry, better, buffer_m, rule, min_outside, t[category] if category else None, cats)
            t = t.set_geometry(gpd.GeoSeries(geometry, index=t.index, crs=crs))[keep]
        t = t.assign(**{source_column: name})
        report[name]["added"] = len(t)
        if len(t):
            kept.append(t)
    if kept:
        out = gpd.GeoDataFrame(pd.concat(kept, ignore_index=True), crs=crs).to_crs(4326)
    else:
        out = gpd.GeoDataFrame({source_column: []}, geometry=[], crs=4326)
    out.attrs["sources"] = report
    return out


__all__ = ["RULES", "combine", "local_crs", "select"]
