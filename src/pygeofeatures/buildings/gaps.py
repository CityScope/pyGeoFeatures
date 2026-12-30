"""Where your own footprints seem to miss buildings: grid cells in which the other sources show clearly more of them."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import geopandas as gpd
import numpy as np
import shapely

from pygeofeatures.priority import local_crs


@dataclass(frozen=True)
class GapRule:
    """When a cell counts as incomplete.

    Attributes:
        cell_m: Side of the square cells, in metres.
        ratio: The other sources must have more than this many times your count.
        min_count: And at least this many buildings.

    Raises:
        ValueError: A value that is not positive.
    """

    cell_m: float = 250.0
    ratio: float = 2.0
    min_count: int = 3

    def __post_init__(self) -> None:
        if self.cell_m <= 0 or self.ratio <= 0 or self.min_count <= 0:
            raise ValueError(f"cell_m, ratio and min_count must be positive, got {self}")


def _points(table: gpd.GeoDataFrame, crs: str) -> np.ndarray:
    """``(x, y)`` of a point inside each polygon."""
    points = table.geometry.to_crs(crs).representative_point()
    return np.column_stack([points.x, points.y]).reshape(-1, 2)


def _count(points: np.ndarray, origin: np.ndarray, cell_m: float) -> Dict[tuple, int]:
    """``{(column, row): buildings}``."""
    keys, counts = np.unique(np.floor((points - origin) / cell_m).astype(np.int64), axis=0, return_counts=True)
    return dict(zip(map(tuple, keys.tolist()), counts.tolist()))


def gap_areas(own: gpd.GeoDataFrame, others: gpd.GeoDataFrame, rule: GapRule = GapRule()) -> gpd.GeoDataFrame:
    """Cells where your footprints seem incomplete.

    The grid starts at the south-west corner of the footprints.

    Args:
        own: Your footprints.
        others: Footprints of the other sources, without overlaps among them.
        rule: When a cell counts.

    Returns:
        One square per cell (EPSG:4326) with ``own_count`` and ``other_count``.
    """
    crs = local_crs([own, others])
    mine, theirs = _points(own, crs), _points(others, crs)
    bad, squares = [], []
    if len(theirs):
        origin = np.vstack([mine, theirs]).min(axis=0)
        counted = _count(mine, origin, rule.cell_m)
        bad = [(counted.get(k, 0), v, k) for k, v in _count(theirs, origin, rule.cell_m).items()
               if v >= rule.min_count and v > rule.ratio * counted.get(k, 0)]
        corners = [origin + np.array(k) * rule.cell_m for _, _, k in bad]
        squares = [shapely.box(x, y, x + rule.cell_m, y + rule.cell_m) for x, y in corners]
    squares = gpd.GeoSeries(squares, crs=crs).segmentize(rule.cell_m / 10).to_crs(4326)
    return gpd.GeoDataFrame({"own_count": [a for a, _, _ in bad], "other_count": [b for _, b, _ in bad]}, geometry=squares, crs=4326)


def in_areas(table: gpd.GeoDataFrame, areas: gpd.GeoDataFrame) -> np.ndarray:
    """Which footprints have their point inside the areas.

    Args:
        table: Footprints (EPSG:4326 or any other system).
        areas: Polygons.

    Returns:
        One flag per footprint.
    """
    inside = np.zeros(len(table), bool)
    if len(table) and len(areas):
        points = table.geometry.to_crs(4326).representative_point()
        rows, _ = shapely.STRtree(areas.to_crs(4326).geometry.to_numpy()).query(points.to_numpy(), predicate="intersects")
        inside[rows] = True
    return inside


__all__ = ["GapRule", "gap_areas", "in_areas"]
