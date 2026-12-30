"""Window of the global Cloud Optimized GeoTIFF of GHS-BUILT-H in the public bucket of the JRC. No key."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import numpy as np

from ....cache import default_cache_dir
from ....clients.raster import area_key, bounds_of, clip, sample

EPOCH = 2018
URL = "https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-built-h-anbh/r2023a/4326/3asec/2018/GHS_BUILT_H_ANBH_E2018_GLOBE_R2023A_4326_3ss_V1_0.tif"
MIN_HEIGHT_M = 1.0   # the product gives about 0 where nothing is built


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> Path:
    """Average net building height of the cells of an area.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.

    Returns:
        GeoTIFF in EPSG:4326, 3 arc seconds, metres. Cells without buildings are 0.
    """
    box = bounds_of(aoi)
    out = Path(cache_dir or default_cache_dir()) / "buildings" / "ghsl_height" / f"ghsl_height_{area_key(box)}.tif"
    return out if out.exists() and not refresh else clip([URL], box, out, source="ghsl")


def heights(footprints: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None) -> np.ndarray:
    """Average height of the cell of every footprint.

    Args:
        footprints: Footprints (with a CRS).
        cache_dir: Cache folder; ``None`` = the package's cache.

    Returns:
        Metres per footprint, NaN where the cell has no buildings.
    """
    if not len(footprints):
        return np.empty(0)
    values = sample(download(footprints, cache_dir), footprints).to_numpy(float)
    return np.where(values >= MIN_HEIGHT_M, values, np.nan)


__all__ = ["EPOCH", "MIN_HEIGHT_M", "URL", "download", "heights"]
