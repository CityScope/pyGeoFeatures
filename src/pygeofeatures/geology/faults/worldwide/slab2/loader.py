"""Clip of the Slab2 grids of the zones that cover an area."""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Sequence, Union

import numpy as np

from .....cache import default_cache_dir
from .....clients.http import request
from .....clients.raster import area_key, bounds_of, write
from .....clients.resumable import download as fetch

ITEMS = "https://www.sciencebase.gov/catalog/items?parentId=5aa1b00ee4b0b1c392e86467&format=json&max=100&fields=title,files"
#: band name and file code; depth is km positive down, dip and strike are degrees
BANDS = {"depth_km": "dep", "dip_deg": "dip", "strike_deg": "str"}

REGIONS: dict[str, tuple[float, float, float, float]] = {
    "alu": (-180.0, 49.0, -140.0, 62.0),
    "cal": (-130.0, 38.0, -121.0, 52.0),
    "cam": (-100.0, 5.0, -76.0, 20.0),
    "car": (-84.0, 8.0, -58.0, 22.0),
    "cas": (-130.0, 38.0, -121.0, 52.0),
    "cot": (119.0, 0.0, 128.0, 8.0),
    "hal": (125.0, -4.0, 134.0, 4.0),
    "hel": (19.0, 33.0, 30.0, 40.0),
    "him": (76.0, 22.0, 98.0, 33.0),
    "hin": (92.0, 14.0, 100.0, 27.0),
    "izu": (136.0, 20.0, 148.0, 36.0),
    "ker": (-180.0, -40.0, -172.0, -14.0),
    "kur": (140.0, 36.0, 165.0, 55.0),
    "mak": (56.0, 23.0, 68.0, 28.0),
    "man": (120.0, 11.0, 128.0, 17.0),
    "mue": (-72.0, 16.0, -62.0, 20.0),
    "pam": (68.0, 33.0, 76.0, 40.0),
    "phi": (120.0, 5.0, 130.0, 20.0),
    "png": (140.0, -11.0, 158.0, -2.0),
    "puy": (164.0, -50.0, 170.0, -44.0),
    "ryu": (118.0, 20.0, 132.0, 33.0),
    "sam": (-82.0, -57.0, -62.0, 10.0),
    "sco": (-60.0, -62.0, -20.0, -53.0),
    "sol": (150.0, -12.0, 163.0, -4.0),
    "sul": (118.0, 0.0, 128.0, 6.0),
    "sum": (92.0, -10.0, 110.0, 8.0),
    "van": (164.0, -24.0, 174.0, -10.0),
}

def select_regions(box: Sequence[float]) -> List[str]:
    """Slab2 zones whose box intersects an area.

    Args:
        box: ``(west, south, east, north)`` in degrees.

    Returns:
        Zone codes of :data:`REGIONS`.
    """
    w, s, e, n = box
    return [c for c, (rw, rs, re_, rn) in REGIONS.items() if rw <= e and re_ >= w and rs <= n and rn >= s]


def _files(regions: Sequence[str], folder: Path) -> dict:
    """``{(zone, code): path}`` of the grids, downloaded once."""
    found, index = {}, None
    for region in regions:
        for code in BANDS.values():
            local = sorted(folder.glob(f"{region}_slab2_{code}_*.grd"))
            if not local:
                if index is None:
                    items = request(ITEMS).json()["items"]
                    index = {f["name"]: f["url"] for item in items for f in item.get("files", []) if f["name"].endswith(".grd")}
                names = sorted(n for n in index if n.startswith(f"{region}_slab2_{code}_"))
                if not names:
                    raise FileNotFoundError(f"no Slab2 {code} grid published for zone {region!r}")
                local = [fetch(index[names[-1]], folder, names[-1])]
            found[region, code] = local[-1]
    return found


def _window(path: Path, box: Sequence[float]) -> tuple:
    """Values of one grid inside a box (longitudes as -180..180) and the transform; grids use 0..360."""
    import rasterio
    from rasterio.windows import Window

    with rasterio.open(path) as src:
        t = src.transform
        shift = 360.0 if src.bounds.right > 180.0 else 0.0
        west = box[0] + (shift if box[0] < 0 else 0.0)
        col = int(np.floor((west - t.c) / t.a))
        width = max(int(np.ceil((box[2] - box[0]) / t.a)) + 1, 1)
        row = int(np.floor((box[3] - t.f) / t.e))
        height = max(int(np.ceil((box[1] - t.f) / t.e)) - row, 1)
        window = Window(col, row, width, height)
        data = src.read(1, window=window, boundless=True, fill_value=np.nan).astype("float32")
        if src.nodata is not None and not np.isnan(src.nodata):
            data[data == src.nodata] = np.nan
        transform = src.window_transform(window)
    if transform.c >= 180.0:
        transform = rasterio.Affine(transform.a, transform.b, transform.c - 360.0, transform.d, transform.e, transform.f)
    return data, transform


def download(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, region: Optional[Union[str, Sequence[str]]] = None) -> Path:
    """Slab depth, dip and strike of an area as a 3 band GeoTIFF on the 0.05 degree grid.

    Args:
        aoi: Area of interest; the grid cells that touch its box are kept.
        cache_dir: Cache folder; ``None`` = the package's cache.
        region: Zone code or codes; ``None`` = the zones whose box intersects the area. Where two zones overlap
            the first one with a value is used.

    Returns:
        GeoTIFF with the bands of :data:`BANDS`, NaN where there is no slab.

    Raises:
        ValueError: No zone covers the area or a code is unknown.
    """
    box = bounds_of(aoi)
    regions = [region] if isinstance(region, str) else list(region or select_regions(box))
    if not regions or any(r not in REGIONS for r in regions):
        raise ValueError(f"no valid Slab2 zone for {box} (got {regions}); codes: {sorted(REGIONS)}")
    root = Path(cache_dir or default_cache_dir()) / "geology" / "slab2"
    out = root / f"slab2_{'-'.join(regions)}_{area_key(box)}.tif"
    if out.exists():
        return out
    files = _files(regions, root)
    bands, transform = [], None
    for code in BANDS.values():
        merged = None
        for r in regions:
            data, window_transform = _window(files[r, code], box)
            transform = transform or window_transform
            merged = data if merged is None else np.where(np.isnan(merged), data, merged)
        bands.append(-merged if code == "dep" else merged)
    return write(out, np.stack(bands), transform, "EPSG:4326", np.nan, list(BANDS), source="slab2")
