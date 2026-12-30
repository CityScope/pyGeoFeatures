"""Building heights from a surface model whose pixels are larger than the buildings.

A 15 or 30 m pixel mixes several buildings and the street between them. Its
height above ground is close to the sum of the heights of its buildings, each
times the share of the pixel it covers. :func:`unmix_heights` solves all the
buildings together from that relation, and :func:`gem15_heights` applies it to
the surface and ground of GEM-15.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple, Union

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from affine import Affine
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.linalg import cg

from pygeofeatures.terrain.worldwide import gem15

# Weight of the plain mean of the pixels of a building against the unmixing.
# Low values amplify the noise of the pixels, high values return the plain mean.
PRIOR_WEIGHT = 0.5

# Pixels with less building than this say little about any building.
MIN_COVER = 0.05

# Lower values mean that the surface model does not show the building.
MIN_PLAUSIBLE_HEIGHT_M = 1.0

# Margin around the buildings, in degrees.
MARGIN_DEG = 0.001


def cover_shares(geometries: np.ndarray, transform: Affine, shape: tuple[int, int]) -> csr_matrix:
    """Share of every pixel that each building covers.

    Args:
        geometries (np.ndarray): Building polygons, in the CRS of the raster.
        transform (Affine): Transform of a north-up raster.
        shape (tuple[int, int]): ``(rows, columns)`` of the raster.

    Returns:
        csr_matrix: One row per pixel (row-major order), one column per
            building. Where footprints overlap, the sum of a row is at most 1.
    """
    rows, cols = shape
    west, south, east, north = shapely.bounds(geometries).T
    empty = ~np.isfinite(west)
    first_col = np.clip(np.floor((np.where(empty, 0, west) - transform.c) / transform.a), 0, cols).astype(int)
    last_col = np.clip(np.ceil((np.where(empty, 0, east) - transform.c) / transform.a), 0, cols).astype(int)
    first_row = np.clip(np.floor((np.where(empty, 0, north) - transform.f) / transform.e), 0, rows).astype(int)
    last_row = np.clip(np.ceil((np.where(empty, 0, south) - transform.f) / transform.e), 0, rows).astype(int)

    width = np.where(empty, 0, last_col - first_col)
    count = width * np.where(empty, 0, last_row - first_row)
    building = np.repeat(np.arange(len(geometries)), count)
    order = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    row = first_row[building] + order // np.maximum(width[building], 1)
    col = first_col[building] + order % np.maximum(width[building], 1)

    x, y = transform.c + col * transform.a, transform.f + row * transform.e
    cells = shapely.box(x, y + transform.e, x + transform.a, y)
    area = shapely.area(shapely.intersection(geometries[building], cells))
    share = area / abs(transform.a * transform.e)
    cover = coo_matrix((share, (row * cols + col, building)), shape=(rows * cols, len(geometries))).tocsr()
    total = np.asarray(cover.sum(axis=1)).ravel()
    return (diags(1.0 / np.maximum(total, 1.0), dtype=float) @ cover).tocsr()


def unmix_heights(above_ground: np.ndarray, cover: csr_matrix, prior_weight: float = PRIOR_WEIGHT) -> np.ndarray:
    """Building heights that explain a coarse height raster.

    Minimises ``|cover @ h - above_ground|^2 + prior_weight^2 |h - mean|^2``,
    where ``mean`` is the mean of the pixels of each building weighted by its cover.

    Args:
        above_ground (np.ndarray): Height above ground, NaN where unknown.
        cover (csr_matrix): Result of :func:`cover_shares` for that raster.
        prior_weight (float): Weight of the plain mean, above 0.

    Returns:
        np.ndarray: One height per building in metres, NaN where the raster has no value.

    Raises:
        ValueError: If ``prior_weight`` is not positive.
    """
    if prior_weight <= 0:
        raise ValueError("prior_weight must be above 0")
    values = np.asarray(above_ground, dtype=float).ravel()
    known = np.isfinite(values)
    seen = np.asarray(cover[known].sum(axis=0)).ravel()
    has_value = seen > 0
    mean = np.zeros(cover.shape[1])
    mean[has_value] = (cover[known].T @ values[known])[has_value] / seen[has_value]
    mean = np.maximum(mean, 0.0)

    used = known & (np.asarray(cover.sum(axis=1)).ravel() > MIN_COVER)
    shares, target = cover[used], np.maximum(values[used], 0.0)
    ridge = prior_weight**2
    normal = shares.T @ shares + diags(np.full(cover.shape[1], ridge), dtype=float)
    heights, _ = cg(normal, shares.T @ target + ridge * mean, x0=mean, rtol=1e-6)
    return np.where(has_value, np.maximum(heights, 0.0), np.nan)


def _read(path: Union[str, Path]) -> Tuple[np.ndarray, Affine, rasterio.crs.CRS]:
    """First band with NaN for nodata, its transform and its CRS."""
    with rasterio.open(path) as src:
        return src.read(1, masked=True).astype(float).filled(np.nan), src.transform, src.crs


def gem15_heights(footprints: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None, prior_weight: float = PRIOR_WEIGHT) -> np.ndarray:
    """Height of every building from GEM-15, surface minus ground.

    Give all the buildings of the area in one call. A building that is missing passes its height to its neighbours.

    Args:
        footprints (gpd.GeoDataFrame): Footprints (with a CRS).
        cache_dir (str | Path | None): Cache folder. ``None`` = the package's cache.
        prior_weight (float): See :func:`unmix_heights`.

    Returns:
        np.ndarray: Height in metres per footprint. NaN where GEM-15 has no value or shows less than ``MIN_PLAUSIBLE_HEIGHT_M``.

    Raises:
        ValueError: No cell of GEM-15 is published for the area.
    """
    if not len(footprints):
        return np.empty(0)
    west, south, east, north = footprints.to_crs(4326).total_bounds
    box = (west - MARGIN_DEG, south - MARGIN_DEG, east + MARGIN_DEG, north + MARGIN_DEG)
    surface, transform, crs = _read(gem15.download(box, cache_dir, band="dsm"))
    ground, _, _ = _read(gem15.download(box, cache_dir, band="dtm"))
    geometries = shapely.make_valid(footprints.geometry.to_crs(crs).to_numpy())
    heights = unmix_heights(surface - ground, cover_shares(geometries, transform, surface.shape), prior_weight)
    heights[heights < MIN_PLAUSIBLE_HEIGHT_M] = np.nan
    return heights
