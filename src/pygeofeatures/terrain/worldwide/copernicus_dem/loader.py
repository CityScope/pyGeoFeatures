"""Tiles of 1x1 degree of the public Copernicus GLO-30 bucket."""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Sequence, Union

from ....clients.raster import exists
from .. import window

_NAME = "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM"
URL = "https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
NODATA = window.NODATA


def _tiles(box: Sequence[float]) -> List[str]:
    """Addresses of the tiles of a box, named by their south-west corner."""
    names = []
    for lat, lon in window.corners(box):
        ns, ew = window.hemisphere(lat, lon)
        names.append(_NAME.format(ns=ns, lat=abs(lat), ew=ew, lon=abs(lon)))
    return [URL.format(name=name) for name in names]


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> Path:
    """Elevation of the area, a surface model.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.

    Returns:
        GeoTIFF in EPSG:4326, metres, nodata :data:`NODATA`.

    Raises:
        ValueError: No tile is published for the area.
    """
    return window.download(aoi, cache_dir, refresh, "copernicus_dem", "glo30",
                           lambda box: [url for url in _tiles(box) if exists(url)])
