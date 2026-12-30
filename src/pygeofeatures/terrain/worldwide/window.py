"""Window of an area from the Cloud Optimized GeoTIFF elevation models that need no key."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence, Tuple, Union

from ...cache import default_cache_dir
from ...clients.raster import area_key, bounds_of, clip

#: parts of the box that no published tile covers
NODATA = -32767.0


def corners(box: Sequence[float], size: int = 1) -> List[Tuple[int, int]]:
    """South-west corners of the cells of a degree grid that cover a box.

    Args:
        box: ``(west, south, east, north)`` in EPSG:4326.
        size: Side of a cell in degrees.

    Returns:
        ``(latitude, longitude)`` of each cell.
    """
    lons = range(math.floor(box[0] / size) * size, math.floor(box[2] / size) * size + 1, size)
    lats = range(math.floor(box[1] / size) * size, math.floor(box[3] / size) * size + 1, size)
    return [(lat, lon) for lat in lats for lon in lons]


def hemisphere(lat: int, lon: int) -> Tuple[str, str]:
    """Letters of the hemispheres of a tile corner.

    Args:
        lat: Latitude.
        lon: Longitude.

    Returns:
        ``("N" or "S", "E" or "W")``.
    """
    return "N" if lat >= 0 else "S", "E" if lon >= 0 else "W"


def download(aoi: Any, cache_dir: Optional[Union[str, Path]], refresh: bool, folder: str, prefix: str,
             sources: Callable[[Sequence[float]], Sequence[str]]) -> Path:
    """The pixels that touch the box of an area, read once and kept in the cache.

    Args:
        aoi: Area of interest.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.
        folder: Folder of the source inside the cache.
        prefix: Start of the file name.
        sources: Gives the published tiles of a box.

    Returns:
        GeoTIFF in EPSG:4326, metres, nodata :data:`NODATA`.

    Raises:
        ValueError: No tile is published for the area.
    """
    box = bounds_of(aoi)
    out = Path(cache_dir or default_cache_dir()) / "geography" / folder / f"{prefix}_{area_key(box)}.tif"
    if out.exists() and not refresh:
        return out
    return clip(sources(box), box, out, NODATA, source=folder)
