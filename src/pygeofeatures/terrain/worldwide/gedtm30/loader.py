"""The single global Cloud Optimized GeoTIFF of GEDTM30.

The file declares a scale of 0.1 but its values are already metres, so the scale is not applied.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Sequence, Union

from .. import window

URL = ("https://s3.opengeohub.org/global/dtm/v1.2/"
       "gedtm_rf_m_30m_s_20060101_20151231_go_epsg.4326.3855_v1.2.tif")
NODATA = window.NODATA
#: latitudes of the raster
_SOUTH, _NORTH = -65.0, 85.0


def _tiles(box: Sequence[float]) -> List[str]:
    """The global raster, or nothing outside its latitudes."""
    return [URL] if box[3] >= _SOUTH and box[1] <= _NORTH else []


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> Path:
    """Bare earth elevation of the area.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.

    Returns:
        GeoTIFF in EPSG:4326, metres, nodata :data:`NODATA`.

    Raises:
        ValueError: The area is outside the latitudes of the model.
    """
    return window.download(aoi, cache_dir, refresh, "gedtm30", "gedtm30_v1.2", _tiles)
