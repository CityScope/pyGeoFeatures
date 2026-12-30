"""Tiles of 1x1 degree inside the 10x10 degree zips of FABDEM, read without downloading the zip."""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Sequence, Tuple, Union

from ....clients.raster import GDAL_HTTP, exists
from .. import window

URL = "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/{archive}_FABDEM_V1-2.zip"
NODATA = window.NODATA


def _corner(lat: int, lon: int) -> str:
    """Name of a corner, for example ``N08W080``."""
    ns, ew = window.hemisphere(lat, lon)
    return f"{ns}{abs(lat):02d}{ew}{abs(lon):03d}"


def _tiles(box: Sequence[float]) -> List[Tuple[str, str]]:
    """Address of the zip and name inside it of each tile of a box."""
    found = []
    for lat, lon in window.corners(box):
        lat0, lon0 = lat // 10 * 10, lon // 10 * 10
        url = URL.format(archive=f"{_corner(lat0, lon0)}-{_corner(lat0 + 10, lon0 + 10)}")
        found.append((url, f"{_corner(lat, lon)}_FABDEM_V1-2.tif"))
    return found


def _published(box: Sequence[float]) -> List[str]:
    """GDAL paths of the published tiles of a box. A zip has no tile for open sea."""
    import rasterio

    paths = []
    for url, member in _tiles(box):
        if not exists(url):
            continue
        path = f"/vsizip//vsicurl/{url}/{member}"
        try:
            with rasterio.Env(**GDAL_HTTP), rasterio.open(path):
                paths.append(path)
        except rasterio.errors.RasterioIOError as exc:
            if "does not exist in the file system" not in str(exc):
                raise
    return paths


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> Path:
    """Bare earth elevation of the area. Non commercial use only (CC BY-NC-SA 4.0).

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.

    Returns:
        GeoTIFF in EPSG:4326, metres, nodata :data:`NODATA`.

    Raises:
        ValueError: No tile is published for the area.
    """
    return window.download(aoi, cache_dir, refresh, "fabdem", "fabdem_v1-2", _published)
