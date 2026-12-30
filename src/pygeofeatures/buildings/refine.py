"""Optional removals before the sources are combined: footprints on non-building areas, and sources limited to the gaps of your layers."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from pygeofeatures.buildings.areas import AREA_SOURCES, AREA_TYPES, non_building_areas
from pygeofeatures.buildings.gaps import GapRule, gap_areas, in_areas
from pygeofeatures.priority import combine, local_crs

logger = logging.getLogger(__name__)

Tables = Dict[str, gpd.GeoDataFrame]
Notes = Dict[str, Dict[str, object]]


def share_inside(footprints: gpd.GeoDataFrame, areas: gpd.GeoSeries) -> np.ndarray:
    """Share (0 to 1) of each footprint inside the areas; overlapping areas count once.

    Args:
        footprints: Polygons.
        areas: Polygons, any coordinate system.

    Returns:
        One share per footprint.
    """
    out = np.zeros(len(footprints))
    if not len(footprints) or not len(areas):
        return out
    crs = local_crs([footprints])
    geometry = np.asarray(footprints.geometry.to_crs(crs).values)
    other = np.asarray(areas.to_crs(crs).values)
    rows, hits = shapely.STRtree(other).query(geometry, predicate="intersects")
    order = np.argsort(rows, kind="stable")
    rows, hits = rows[order], hits[order]
    unique, start = np.unique(rows, return_index=True)
    for row, group in zip(unique, np.split(hits, start[1:])):
        covered = shapely.union_all(shapely.intersection(geometry[row], other[group]))
        out[row] = shapely.area(covered) / max(shapely.area(geometry[row]), 1e-30)
    return np.minimum(out, 1.0)


def veto_tables(tables: Mapping[str, gpd.GeoDataFrame], order: Sequence[str], aoi: gpd.GeoDataFrame, types: Sequence[str], overlap: float,
                cache_dir: Optional[Union[str, Path]]) -> Tuple[Tables, Notes]:
    """Drop the footprints lying on non-building areas mapped by a better source.

    Args:
        tables: ``{source: footprints}``.
        order: Sources, best first; also those that gave no footprints.
        aoi: Area of interest.
        types: Area types.
        overlap: A footprint is dropped when a larger share than this is on the areas.
        cache_dir: Cache folder.

    Returns:
        The tables, and per source ``vetoed`` (rows dropped) or ``areas_error``.
    """
    out, notes, mapped = dict(tables), {}, []
    for position, source in enumerate(order):
        table = out.get(source)
        if mapped and table is not None and len(table):
            keep = share_inside(table, gpd.GeoSeries(pd.concat(mapped, ignore_index=True), crs=4326)) <= overlap
            notes.setdefault(source, {})["vetoed"] = int((~keep).sum())
            out[source] = table[keep].reset_index(drop=True)
        if source in AREA_SOURCES and any(len(tables.get(s, ())) for s in order[position + 1:]):
            try:
                mapped.append(non_building_areas(source, aoi, types, cache_dir).geometry)
            except Exception as exc:  # noqa: BLE001 -- the footprints are still good without the areas
                notes.setdefault(source, {})["areas_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                logger.warning("areas of %s not used: %s", source, notes[source]["areas_error"])
    return out, notes


def gap_tables(tables: Mapping[str, gpd.GeoDataFrame], order: Sequence[str], own: Sequence[str], rule: GapRule,
               buffer_m: float, inside: Optional[gpd.GeoDataFrame] = None) -> Tuple[Tables, Notes]:
    """Limit the sources ranked below your first layer to the cells where your layers seem incomplete.

    Args:
        tables: ``{source: footprints}``.
        order: Sources, best first.
        own: Names of your layers.
        rule: When a cell counts.
        buffer_m: Buffer used to join the other sources before counting.
        inside: Count only the footprints in this area; ``None`` = all.

    Returns:
        The tables, and per source ``outside_gaps`` (rows left out); your first layer gets ``gap_cells`` and ``gap_areas``
        (``(west, south, east, north)`` of each cell). Without any footprint of yours nothing is limited.
    """
    out = dict(tables)
    mine = [tables[n] for n in own if n in tables and len(tables[n])]
    if not mine:
        return out, {}
    others = {s: tables[s] for s in order if s not in own and s in tables}
    counted = [pd.concat(mine, ignore_index=True), combine(others, buffer_m, rule="touch")]
    if inside is not None:
        counted = [t[in_areas(t, inside)] if len(t) else t for t in counted]
    cells = gap_areas(*counted, rule)
    first = min(order.index(n) for n in own)
    notes: Notes = {order[first]: {"gap_cells": len(cells), "gap_areas": [tuple(b) for b in cells.geometry.bounds.to_numpy().tolist()]}}
    for source in order[first + 1:]:
        if source in own or source not in out or not len(out[source]):
            continue
        keep = in_areas(out[source], cells)
        notes[source] = {"outside_gaps": int((~keep).sum())}
        out[source] = out[source][keep].reset_index(drop=True)
    return out, notes


def refine(tables: Mapping[str, gpd.GeoDataFrame], order: Sequence[str], own: Sequence[str], aoi: gpd.GeoDataFrame,
           veto: Union[bool, Sequence[str]], veto_overlap: float, gaps: Union[bool, GapRule], buffer_m: float,
           cache_dir: Optional[Union[str, Path]], inside: Optional[gpd.GeoDataFrame] = None) -> Tuple[Tables, Notes]:
    """The veto and then the gap limit, each only when asked.

    Args:
        tables: ``{source: footprints}``.
        order: Sources, best first.
        own: Names of your layers.
        aoi: Area of interest.
        veto: ``False``, ``True`` (every area type) or a list of :data:`~pygeofeatures.buildings.areas.AREA_TYPES`.
        veto_overlap: See :func:`veto_tables`.
        gaps: ``False``, ``True`` (default rule) or a :class:`~pygeofeatures.buildings.gaps.GapRule`.
        buffer_m: See :func:`gap_tables`.
        cache_dir: Cache folder.
        inside: See :func:`gap_tables`.

    Returns:
        The tables to combine, and the notes of every source.
    """
    out, notes = dict(tables), {}
    if veto:
        types: List[str] = list(AREA_TYPES) if veto is True else [veto] if isinstance(veto, str) else list(veto)
        out, notes = veto_tables(out, order, aoi, types, veto_overlap, cache_dir)
    if gaps:
        out, more = gap_tables(out, order, own, GapRule() if gaps is True else gaps, buffer_m, inside)
        for source, values in more.items():
            notes.setdefault(source, {}).update(values)
    return out, notes


def check_options(own: Sequence[str], veto: Union[bool, Sequence[str]], veto_overlap: float, gaps: Union[bool, GapRule]) -> None:
    """Fail before any download.

    Args:
        own: Names of your layers.
        veto: See :func:`refine`.
        veto_overlap: See :func:`veto_tables`.
        gaps: See :func:`refine`.

    Raises:
        ValueError: Unknown area type, a share outside 0 to 1, or ``gaps`` without a layer of yours.
    """
    if veto and veto is not True:
        unknown = [t for t in ([veto] if isinstance(veto, str) else veto) if t not in AREA_TYPES]
        if unknown:
            raise ValueError(f"unknown area types {unknown}; known: {AREA_TYPES}")
    if not 0 <= veto_overlap <= 1:
        raise ValueError(f"veto_overlap must be between 0 and 1, got {veto_overlap}")
    if gaps and not own:
        raise ValueError("gaps needs a layer of your own: pass own={name: layer}")


__all__ = ["share_inside", "veto_tables", "gap_tables", "refine", "check_options"]
