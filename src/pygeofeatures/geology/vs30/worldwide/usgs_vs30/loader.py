"""Window of the global grid, read by byte ranges (the whole file is not downloaded)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

from .....cache import default_cache_dir
from .....clients.raster import area_key, bounds_of, clip

URL = "https://apps.usgs.gov/shakemap_geodata/vs30/global_vs30.grd"


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> Path:
    """Vs30 of the area in m/s.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.

    Returns:
        GeoTIFF in EPSG:4326 with the nodata value of the published grid. Water is 600.
    """
    box = bounds_of(aoi)
    out = Path(cache_dir or default_cache_dir()) / "geology" / "usgs_vs30" / f"vs30_{area_key(box)}.tif"
    if out.exists() and not refresh:
        return out
    return clip([URL], box, out, source="usgs_vs30")
