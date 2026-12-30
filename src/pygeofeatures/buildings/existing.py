"""Share of each H3 cell's floor area that already existed in a given year."""
from __future__ import annotations

from typing import Iterable

import geopandas as gpd
import numpy as np
import pandas as pd
import polars as pl


def existing_share(buildings: gpd.GeoDataFrame, resolution: int, years: Iterable[int]) -> pl.DataFrame:
    """Share of the built floor area of each H3 cell that existed at the end of each year.

    A building belongs to the cell of its representative point and exists if ``year_built <= year``. Buildings without a
    year (or year <= 0) count as existing. Demolished buildings are not in the sources, so they are not counted.

    Args:
        buildings: Buildings in the unified schema (``year_built``, ``built_area_m2``), EPSG:4326.
        resolution: H3 resolution.
        years: Calendar years.

    Returns:
        Columns ``h3_cell`` (str), ``year`` (int), ``existing_share`` (0-1); one row per cell with buildings and year.
        A cell without floor area has share 1.
    """
    import h3ronpy
    import h3ronpy.vector as hv

    years = np.unique(np.fromiter(years, dtype=np.int64))
    b = buildings[buildings.geometry.notna() & ~buildings.geometry.is_empty]
    if not len(b) or not len(years):
        return pl.DataFrame(schema={"h3_cell": pl.String, "year": pl.Int64, "existing_share": pl.Float64})
    p = b.geometry.representative_point()
    cells = np.asarray(hv.coordinates_to_cells(p.y.to_numpy(), p.x.to_numpy(), resolution)).astype(np.uint64)
    u, inv = np.unique(cells, return_inverse=True)
    area = np.nan_to_num(pd.to_numeric(b["built_area_m2"], errors="coerce").to_numpy(float))
    built = np.nan_to_num(pd.to_numeric(b["year_built"], errors="coerce").to_numpy(float))
    total = np.bincount(inv, weights=area, minlength=len(u))
    share = np.ones((len(years), len(u)))
    for i, year in enumerate(years):
        old = np.bincount(inv, weights=np.where(built <= year, area, 0.0), minlength=len(u))
        np.divide(old, total, out=share[i], where=total > 0)
    names = h3ronpy.cells_to_string(u).to_pylist()
    return pl.DataFrame({"h3_cell": names * len(years), "year": np.repeat(years, len(u)), "existing_share": share.ravel()})
