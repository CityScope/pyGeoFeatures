"""Cloud Optimized GeoTIFFs of GEM-15 v1.1, one per cell of 1 degree, in the UTM zone of the cell."""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Sequence, Union

from ....cache import default_cache_dir
from ....clients.raster import area_key, bounds_of, clip, exists
from .. import window

URL = "https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/{group}/{cell}/{file}/zall/mosaic.tif"
NODATA = window.NODATA
#: band name: file and band number inside it
BANDS = {"dtm": ("dtm", 1), "dsm": ("dsm", 1), "dsm_percentile_5": ("dsm", 2), "dsm_percentile_50": ("dsm", 3),
         "dsm_percentile_95": ("dsm", 4), "dsm_std": ("dsm", 5)}


def _signed(value: int, plus: str = "") -> str:
    """A degree with the letter of its sign."""
    return f"m{-value}" if value < 0 else f"{plus}{value}"


def tile_url(lat: int, lon: int, file: str = "dtm") -> str:
    """Address of a cell.

    Args:
        lat: Latitude of its south side.
        lon: Longitude of its west side.
        file: ``"dtm"`` or ``"dsm"``.

    Returns:
        The address, published or not.
    """
    group = f"{_signed(lat // 10 * 10, 'p')}_{_signed(lon // 10 * 10, 'p')}"
    return URL.format(group=group, cell=f"w{_signed(lon)}s{_signed(lat)}", file=file)


def _tiles(box: Sequence[float], file: str) -> List[str]:
    """The published cells of a box. The first one, that of the centre when it is published, gives the UTM zone of the result."""
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    cells = sorted(window.corners(box), key=lambda c: abs(c[0] + 0.5 - y) + abs(c[1] + 0.5 - x))
    return [url for lat, lon in cells if exists(url := tile_url(lat, lon, file))]


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False, band: str = "dtm") -> Path:
    """Elevation of the area.

    Args:
        aoi: Area of interest; the pixels that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Read again even when cached.
        band: A key of :data:`BANDS`. ``"dtm"`` is bare earth, ``"dsm"`` has buildings and trees.

    Returns:
        GeoTIFF of one band in the UTM zone of the centre of the area, 15 m pixels, metres, nodata :data:`NODATA`. The pixels are those
        published. Only cells of another UTM zone are resampled.

    Raises:
        ValueError: Unknown band, or no cell is published for the area.
    """
    if band not in BANDS:
        raise ValueError(f"band must be one of {list(BANDS)}, not {band!r}")
    box = bounds_of(aoi)
    out = Path(cache_dir or default_cache_dir()) / "geography" / "gem15" / f"gem15_v1.1_{band}_{area_key(box)}.tif"
    if out.exists() and not refresh:
        return out
    file, number = BANDS[band]
    return clip(_tiles(box, file), box, out, NODATA, bands=[number], source="gem15" if band == "dtm" else f"gem15_{band}")
