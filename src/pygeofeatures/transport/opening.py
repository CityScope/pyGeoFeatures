"""Opening dates of points, matched to stations and roads by place and mode."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from .dates import earliest
from .roads import load_osm_roads
from .stations import MODES, load_osm_stations, load_wikidata_stations

#: largest distance from a point to its station, in metres
MAX_DISTANCE_M = {"rail": 300.0, "metro": 200.0, "tram": 100.0, "bus": 50.0}
#: distances that differ less than this are a tie, broken by the name, in metres
TIE_M = 10.0
_OUT = ("start_date", "end_date", "bound", "source", "source_id", "distance_m")


def opening_dates(points: gpd.GeoDataFrame, area: Any, mode: Optional[str] = None, max_distance: Optional[float] = None, road_distance: float = 30.0,
                  stations: Optional[list] = None, roads: Optional[gpd.GeoDataFrame] = None, pbf: Union[str, Path, None] = None,
                  cache_dir: Optional[Union[str, Path]] = None, client: Any = None) -> gpd.GeoDataFrame:
    """Opening and closing dates of public transport points.

    Each source (Wikidata, OpenStreetMap) gives the nearest station of the same mode; the earliest start of them wins, never one as late as a known rebuild.
    A ``bus`` point still without a start date takes that of the nearest road, with ``bound`` ``lower``: the stop is not older than the road.

    Args:
        points: Points with a CRS. A ``name`` column only breaks ties.
        area: Area that holds the points (see `pygeofeatures.osm.load_features`).
        mode: Column with ``rail``, ``metro``, ``tram`` or ``bus``; None = ``mode`` if there is one. A missing value matches any mode, another value none.
        max_distance: Largest distance to a station, in metres; None = `MAX_DISTANCE_M` of its mode.
        road_distance: Largest distance to a road, in metres.
        stations: Station tables in order of preference; None loads them.
        roads: Road table; None loads it when a bus point needs it.
        pbf: ``.osm.pbf`` of the OpenStreetMap tables; None chooses the source.
        cache_dir: Cache of the Wikidata answers.
        client: See `load_wikidata_stations`.

    Returns:
        ``points`` with ``start_date``, ``end_date`` (partial ISO text), ``bound``, ``source``, ``source_id`` and ``distance_m``; empty without a match.

    Raises:
        ValueError: ``points`` has no CRS, or ``mode`` is not one of its columns.
    """
    if points.crs is None:
        raise ValueError("points need a CRS")
    if mode is not None and mode not in points.columns:
        raise ValueError(f"mode column {mode!r} is not in points")
    out = points.drop(columns=[c for c in _OUT if c in points.columns]).copy()
    for column in _OUT:
        out[column] = pd.Series(np.nan if column == "distance_m" else None, index=out.index, dtype=float if column == "distance_m" else object)
    if not len(out):
        return out
    column = mode or ("mode" if "mode" in points.columns else None)
    modes = np.array([None if pd.isna(m) else m for m in points[column]] if column else [None] * len(points), dtype=object)
    if stations is None:
        wanted = MODES if any(m is None for m in modes) else [m for m in MODES if m in set(modes)]
        stations = [load_wikidata_stations(area, wanted, client, cache_dir), load_osm_stations(area, wanted, pbf)]
    crs = points.estimate_utm_crs()
    geometry = points.geometry.to_crs(crs).values
    names = _names(points)
    found: list[list] = [[] for _ in range(len(points))]
    for table in stations:
        # a thing out of use without a closing date would look open
        table = table[~(table["disused"] & table["end_date"].isna())]
        limits = np.array([max_distance if max_distance is not None else MAX_DISTANCE_M.get(m, max(MAX_DISTANCE_M.values()) if m is None else 0.0) for m in modes])
        near = _pairs(geometry, table.to_crs(crs), limits)
        station_mode = table["mode"].to_numpy(dtype=object)[near["station"]]
        near = near[pd.isna(modes[near["point"]]) | (modes[near["point"]] == station_mode)]
        for point, distance, row in _best(near, table, names):
            found[point].append((distance, row))
    _write(out, found)
    buses = np.flatnonzero((modes == "bus") & out["start_date"].isna().to_numpy())
    if len(buses):
        if roads is None:
            roads = load_osm_roads(area, pbf)
        roads = roads[~roads["disused"]]
        near = _pairs(geometry[buses], roads.to_crs(crs), np.full(len(buses), road_distance))
        near["point"] = buses[near["point"]]
        roads = roads.assign(bound=roads["bound"].where(roads["start_date"].isna(), "lower"), source="osm:road", end_date=None)
        found = [[] for _ in range(len(points))]
        for point, distance, row in _best(near, roads, None):
            if not pd.isna(row["start_date"]):
                found[point].append((distance, row))
        _write(out, found)
    return out


def _names(table: gpd.GeoDataFrame) -> np.ndarray:
    """Names in lower case, None where missing."""
    values = table["name"] if "name" in table.columns else [None] * len(table)
    return np.array([v.strip().casefold() or None if isinstance(v, str) else None for v in values], dtype=object)


def _pairs(points: np.ndarray, table: gpd.GeoDataFrame, limits: np.ndarray) -> pd.DataFrame:
    """``point, station, distance`` of every pair within the limit of the point (positions)."""
    geometry = np.asarray(table.geometry.values)
    point, station = shapely.STRtree(geometry).query(points, predicate="dwithin", distance=limits)
    distance = shapely.distance(np.asarray(points)[point], geometry[station])
    return pd.DataFrame({"point": point, "station": station, "distance": distance})


def _best(near: pd.DataFrame, table: gpd.GeoDataFrame, names: Optional[np.ndarray]):
    """``position of the point, distance, row`` of the best candidate of each point."""
    if near.empty:
        return
    nearest = near.groupby("point")["distance"].transform("min")
    same = np.zeros(len(near), dtype=bool)
    if names is not None:
        mine, theirs = names[near["point"]], _names(table)[near["station"]]
        same = (mine == theirs) & pd.notna(mine)
    near = near.assign(far=near["distance"] > nearest + TIE_M, other=~same).sort_values(["point", "far", "other", "distance"])
    for best in near.drop_duplicates("point").itertuples():
        yield best.point, best.distance, table.iloc[best.station]


def _write(out: gpd.GeoDataFrame, found: list) -> None:
    """Writes the ``(distance, station)`` with the original opening of each point, else the first with a closing date."""
    for point, candidates in enumerate(found):
        best = earliest([row["start_date"] for _, row in candidates], [row.get("rebuilt") for _, row in candidates])
        ends = [row["end_date"] for _, row in candidates if not pd.isna(row["end_date"])]
        if best is None:
            best = next((i for i, (_, row) in enumerate(candidates) if not pd.isna(row["end_date"])), None)
            if best is None:
                continue
            values = {**{c: candidates[best][1][c] for c in ("end_date", "source", "source_id")}, "start_date": None, "bound": None}
        else:
            values = {**{c: candidates[best][1][c] for c in _OUT[:-1]}}
        values["end_date"] = ends[0] if ends else None
        values["distance_m"] = candidates[best][0]
        for column, value in values.items():
            out.iat[point, out.columns.get_loc(column)] = None if column != "distance_m" and pd.isna(value) else value
