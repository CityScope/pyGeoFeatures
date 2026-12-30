"""Values of the sources on footprints: which building matches, heights and floors by priority."""
from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from pygeofeatures.buildings import NO_FOOTPRINT, floors_from_height
from pygeofeatures.priority import local_crs

WORLDWIDE = ("overture", "osm", "gba", "microsoft")   # footprints
HEIGHT_ORDER = ("overture", "osm", "gem15", "gba", "microsoft", "ghsl")   # heights, after the cadasters
_MAPPED = ("overture", "osm")   # their heights go before the floors of any of them
FLOOR_HEIGHT_RANGE_M = (2.0, 6.0)
MIN_MATCH = 0.5
MIN_BUILDINGS = 50
FLOOR_HEIGHT_M = 3.0
_KEPT_AREA_METHODS = ("official", "reported_floor_area")


def remove_overlaps(buildings: gpd.GeoDataFrame, tolerance: float = 0.005) -> gpd.GeoDataFrame:
    """Delete footprints that overlap an earlier one. Nothing is cut.

    Args:
        buildings: Polygons; earlier rows win.
        tolerance: A later polygon is deleted when the overlap is a larger share than this of either polygon.

    Returns:
        The rows kept.
    """
    if len(buildings) < 2:
        return buildings
    geometry = np.asarray(buildings.geometry.values)
    area = np.maximum(shapely.area(geometry), 1e-30)
    late, early = shapely.STRtree(geometry).query(geometry, predicate="intersects")
    pair = early < late
    late, early = late[pair], early[pair]
    overlap = shapely.area(shapely.intersection(geometry[late], geometry[early]))
    bad = (overlap / area[late] > tolerance) | (overlap / area[early] > tolerance)
    drop = np.zeros(len(geometry), bool)
    order = np.argsort(late[bad], kind="stable")   # a deleted polygon deletes no other one
    for j, i in zip(late[bad][order], early[bad][order]):
        if not drop[i]:
            drop[j] = True
    return buildings[~drop].reset_index(drop=True)


def single_layer(buildings: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """One source without overlaps: the larger footprint wins, so that a sliver does not delete a building.

    Args:
        buildings: Polygons.

    Returns:
        The rows kept, in their order.
    """
    if len(buildings) < 2:
        return buildings
    order = np.argsort(-shapely.area(np.asarray(buildings.geometry.values)), kind="stable")
    kept = remove_overlaps(buildings.iloc[order].assign(_row=order)).sort_values("_row")
    return kept.drop(columns="_row").reset_index(drop=True)


def _match(footprints: np.ndarray, others: np.ndarray) -> np.ndarray:
    """Per footprint, the row of ``others`` that covers most of it, at least half; -1 when none. A piece of a large building is no match."""
    match = np.full(len(footprints), -1)
    if not len(footprints) or not len(others):
        return match
    i, j = shapely.STRtree(others).query(footprints, predicate="intersects")
    overlap = shapely.area(shapely.intersection(footprints[i], others[j]))
    ok = (overlap > 0) & (overlap >= MIN_MATCH * shapely.area(footprints[i]))
    i, j, overlap = i[ok], j[ok], overlap[ok]
    order = np.lexsort((-overlap, i))
    i, j = i[order], j[order]
    rows, first = np.unique(i, return_index=True)
    match[rows] = j[first]
    return match


def mean_floor_height(ratio: np.ndarray, min_buildings: int = MIN_BUILDINGS, floor_height_m: float = FLOOR_HEIGHT_M) -> Tuple[float, int]:
    """Metres per floor from the height / floors of the buildings that have both.

    Args:
        ratio: Height divided by floors per building, NaN where one is unknown. Values outside 2 to 6 m are not used.
        min_buildings: The mean is used only with more buildings than this.
        floor_height_m: Metres per floor otherwise.

    Returns:
        Metres per floor, and the buildings with both values.
    """
    good = ratio[(ratio >= FLOOR_HEIGHT_RANGE_M[0]) & (ratio <= FLOOR_HEIGHT_RANGE_M[1])]
    return (float(good.mean()) if len(good) > min_buildings else float(floor_height_m)), len(good)


def _tiers(sources: Mapping[str, gpd.GeoDataFrame], own: Sequence[str] = ()) -> List[Tuple[str, gpd.GeoDataFrame]]:
    """``(tier, table with origin)`` in order of height priority; all the cadasters make one tier, own layers keep their place."""
    order = list(sources)
    official = [s for s in order if s not in HEIGHT_ORDER and s not in NO_FOOTPRINT and s not in own and len(sources[s])]
    tiers = []
    if official:
        table = remove_overlaps(pd.concat([single_layer(sources[s]).assign(_origin=s) for s in official], ignore_index=True))
        tiers.append((order.index(official[0]), "cadaster", table))
    tiers += [(order.index(s), s, sources[s].assign(_origin=s)) for s in HEIGHT_ORDER if s in sources and len(sources[s])]
    for name in (s for s in order if s in own and len(sources[s])):
        place = order.index(name)
        at = next((i for i, tier in enumerate(tiers) if tier[0] > place), len(tiers))
        tiers.insert(at, (place, name, sources[name].assign(_origin=name)))
    return [(name, table) for _, name, table in tiers]


def _steps(tiers: Sequence[str]) -> List[Tuple[str, str]]:
    """``(tier, "height" or "floors")`` best first: every tier has its height and then its floors, except Overture and OSM."""
    mapped = [t for t in tiers if t in _MAPPED]
    steps = []
    for tier in tiers:
        steps.append((tier, "height"))
        steps += [(t, "floors") for t in ([tier] if tier not in _MAPPED else mapped if tier == mapped[-1] else [])]
    return steps


def _matched(footprints: np.ndarray, table: gpd.GeoDataFrame, geometry: np.ndarray, column: str) -> Tuple[np.ndarray, np.ndarray]:
    """Positive value of a column of the building matching each footprint (NaN where unknown), and the row of that building (-1)."""
    values = pd.to_numeric(table[column], errors="coerce").to_numpy(float) if column in table else np.full(len(table), np.nan)
    known = np.flatnonzero(values > 0)
    match = _match(footprints, geometry[known])
    row = np.full(len(footprints), -1)
    row[match >= 0] = known[match[match >= 0]]
    return np.where(row >= 0, values[row] if len(values) else np.nan, np.nan), row


def _values(footprints: np.ndarray, table: gpd.GeoDataFrame, crs: str) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Height, its source key, floors, their source key, and whether both come from the same building."""
    geometry = np.asarray(table.geometry.to_crs(crs).values)
    height, by_height = _matched(footprints, table, geometry, "height_m")
    floors, by_floors = _matched(footprints, table, geometry, "floors_above")
    keys = np.append(table["_origin"].to_numpy(object), None)   # row -1 has no source
    return height, keys[by_height], floors, keys[by_floors], (by_height >= 0) & (by_height == by_floors)


def source_values(buildings: gpd.GeoDataFrame, sources: Mapping[str, gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """The height, floors and year of every source, each in its own column.

    The building of a source matches a footprint when it covers at least half of it.

    Args:
        buildings: Footprints (with a CRS).
        sources: ``{source key: table}`` with footprints and any of ``height_m``, ``floors_above`` and ``year_built``.

    Returns:
        A copy with ``<source>_height_m``, ``<source>_floors_above`` and ``<source>_year_built``, only those with some value.
    """
    out = buildings.copy()
    if not len(out):
        return out
    crs = local_crs([buildings])
    footprints = np.asarray(buildings.geometry.to_crs(crs).values)
    for source, table in sources.items():
        if not len(table):
            continue
        geometry = np.asarray(table.geometry.to_crs(crs).values)
        for column in ("height_m", "floors_above", "year_built"):
            values, _ = _matched(footprints, table, geometry, column)
            if not np.isnan(values).all():
                out[f"{source}_{column}"] = values
    return out


def _rebuild_area(b: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """``built_area_m2`` again from the new floors and heights, where the source gave no floor area."""
    if not {"footprint_m2", "built_area_m2", "built_area_method"} <= set(b.columns):
        return b
    fp = pd.to_numeric(b["footprint_m2"], errors="coerce").to_numpy(float)
    floors = b["floors_above"].to_numpy(float)
    from_height = floors_from_height(b["height_m"].to_numpy(float))
    method = np.select([floors > 0, from_height > 0, fp > 0], ["floors_x_footprint", "height_x_footprint", "footprint_only"], None)
    area = np.select([floors > 0, from_height > 0], [fp * floors, fp * from_height], fp)
    keep = b["built_area_method"].isin(_KEPT_AREA_METHODS).to_numpy()
    b["built_area_m2"] = np.where(keep, pd.to_numeric(b["built_area_m2"], errors="coerce"), area)
    b["built_area_method"] = np.where(keep, b["built_area_method"].to_numpy(object), method)
    return b


def complete_heights(buildings: gpd.GeoDataFrame, sources: Mapping[str, gpd.GeoDataFrame], min_buildings: int = MIN_BUILDINGS,
                     floor_height_m: float = FLOOR_HEIGHT_M, *, own: Sequence[str] = ()) -> gpd.GeoDataFrame:
    """Heights and floors of footprints by priority of the sources.

    Order of height: cadaster height, cadaster floors x F, Overture height, OSM height, Overture floors x F, OSM floors x F, GEM-15 height,
    GBA height, Microsoft height, GHS-BUILT-H height. F is the mean floor height of the footprints with both measured values in the sources seen so far, when they are more
    than ``min_buildings``; else ``floor_height_m``. Pairs with a floor height outside 2 to 6 m are not used for F.

    Args:
        buildings: Footprints (with a CRS).
        sources: ``{source key: table}`` with ``height_m``, ``floors_above`` and footprints. Keys other than :data:`HEIGHT_ORDER` are
            cadasters, best first. ``gem15`` and ``ghsl`` are tables of footprints with the heights of :func:`~pygeofeatures.buildings.combined.source_heights`.
        min_buildings: F is measured only with more buildings than this.
        floor_height_m: F otherwise, in metres.
        own: Keys of ``sources`` that are your own layers. Each keeps its place in the order of ``sources``.

    Returns:
        A copy with ``height_m``, ``height_source``, ``height_method`` (``"height"`` or ``"floors"``), ``floor_height_m`` (F, null for a
        measured height), ``floors_above``, ``floors_source``, and ``built_area_m2`` updated when present.
        ``attrs["floor_height"]`` holds F and the number of buildings behind it per step.

    Raises:
        ValueError: ``floor_height_m`` is not positive.
    """
    if floor_height_m <= 0:
        raise ValueError(f"floor_height_m must be positive, got {floor_height_m}")
    n = len(buildings)
    crs = local_crs([buildings])
    footprints = np.asarray(buildings.geometry.to_crs(crs).values)
    height = np.full(n, np.nan)
    floors = np.full(n, np.nan)
    used = np.full(n, np.nan)
    ratio = np.full(n, np.nan)
    height_source, floors_source, method = (np.full(n, None, dtype=object) for _ in range(3))
    steps: Dict[str, Dict[str, object]] = {}
    values = {tier: _values(footprints, table, crs) for tier, table in _tiers(sources, own)}
    for tier, kind in _steps(list(values)):
        h, h_origin, fl, fl_origin, same = values[tier]
        if kind == "height":
            new = np.isnan(height) & ~np.isnan(h)
            height[new], height_source[new], method[new] = h[new], h_origin[new], "height"
            new = np.isnan(floors) & ~np.isnan(fl)
            floors[new], floors_source[new] = fl[new], fl_origin[new]
            r = h / fl
            new = np.isnan(ratio) & same & (r >= FLOOR_HEIGHT_RANGE_M[0]) & (r <= FLOOR_HEIGHT_RANGE_M[1])
            ratio[new] = r[new]
        elif not np.isnan(fl).all():
            f, count = mean_floor_height(ratio, min_buildings, floor_height_m)
            steps[tier] = {"floor_height_m": f, "buildings": count, "measured": count > min_buildings}
            new = np.isnan(height) & ~np.isnan(fl)
            height[new], height_source[new], method[new], used[new] = fl[new] * f, fl_origin[new], "floors", f
    out = buildings.copy()
    out["height_m"], out["floors_above"] = height, floors
    out["height_source"], out["height_method"], out["floor_height_m"], out["floors_source"] = height_source, method, used, floors_source
    out = _rebuild_area(out)
    out.attrs = {**buildings.attrs, "floor_height": steps}
    return out


__all__ = ["WORLDWIDE", "HEIGHT_ORDER", "FLOOR_HEIGHT_RANGE_M", "remove_overlaps", "single_layer", "mean_floor_height", "source_values", "complete_heights"]
