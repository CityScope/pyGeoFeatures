"""Rasters of an area: clip of remote or local tiles, tiles inside zips and sampling on geometries."""
from __future__ import annotations

import hashlib
import math
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd
import requests

from .http import request
from .resumable import download

#: GDAL settings for reading a remote file by byte ranges
GDAL_HTTP = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": 3, "GDAL_HTTP_RETRY_DELAY": 2}
STATISTICS = ("mean", "median", "min", "max", "sum", "majority")


def bounds_of(aoi: Any) -> Tuple[float, float, float, float]:
    """Longitude and latitude bounds of an area.

    Args:
        aoi: GeoDataFrame or GeoSeries (any CRS), shapely geometry in EPSG:4326, ``(west, south, east, north)``
            or the path of a vector file.

    Returns:
        ``(west, south, east, north)`` in EPSG:4326.

    Raises:
        ValueError: The area is empty or its bounds are not in order.
    """
    import geopandas as gpd

    if isinstance(aoi, (str, Path)):
        aoi = gpd.read_file(aoi)
    if isinstance(aoi, (gpd.GeoDataFrame, gpd.GeoSeries)):
        box = tuple((aoi.to_crs(4326) if aoi.crs is not None else aoi).total_bounds)
    elif hasattr(aoi, "bounds"):
        box = aoi.bounds
    else:
        box = tuple(aoi)
    if len(box) != 4 or not (box[0] <= box[2] and box[1] <= box[3]):
        raise ValueError(f"the area must give west <= east and south <= north, got {box}")
    return tuple(float(v) for v in box)  # type: ignore[return-value]


def area_key(box: Sequence[float]) -> str:
    """Short name of a box for cache files.

    Args:
        box: ``(west, south, east, north)``.

    Returns:
        12 hexadecimal characters.
    """
    return hashlib.sha1(",".join(f"{v:.6f}" for v in box).encode()).hexdigest()[:12]


def exists(url: str) -> bool:
    """Whether a file is published.

    Args:
        url: Address of the file.

    Returns:
        ``False`` when the server answers 403 or 404 (a tile without data).

    Raises:
        requests.RequestException: The server could not answer.
    """
    try:
        request(url, method="HEAD")
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code in (403, 404):
            return False
        raise
    return True


def zipped_tile(url: str, member: str, folder: Path) -> Optional[Path]:
    """One file of a published zip, downloaded once.

    Args:
        url: Address of the zip.
        member: Name of the file inside it.
        folder: Cache folder.

    Returns:
        Path of the extracted file, ``None`` when the zip is not published.
    """
    out = folder / member
    if out.exists():
        return out
    if not (folder / url.rsplit("/", 1)[-1]).exists() and not exists(url):
        return None
    archive = download(url, folder)
    if not zipfile.is_zipfile(archive):
        archive.unlink()
        raise RuntimeError(f"{url} is not a zip: the server is unavailable, try later")
    part = out.with_name(out.name + ".part")
    with zipfile.ZipFile(archive) as z, z.open(member) as src, part.open("wb") as dst:
        while chunk := src.read(1 << 20):
            dst.write(chunk)
    part.replace(out)
    archive.unlink()
    return out


def clip(sources: Sequence[Union[str, Path]], box: Sequence[float], out: Path, nodata: Optional[float] = None,
         bands: Optional[Sequence[int]] = None, source: Optional[str] = None) -> Path:
    """The pixels of one or more tiles that touch a box, as one GeoTIFF on the grid of the first tile.

    Tiles in another coordinate system are resampled (bilinear) to that grid and only fill what the others leave empty.

    Args:
        sources: GDAL paths or addresses (``https://`` is read by byte ranges).
        box: ``(west, south, east, north)`` in EPSG:4326.
        out: GeoTIFF to write.
        nodata: Nodata value, also given to the parts no tile covers. ``None`` keeps that of the first tile.
        bands: Band numbers to keep; ``None`` = all.
        source: Name of the source, written in the file (:func:`describe`).

    Returns:
        ``out``.

    Raises:
        ValueError: No source.
    """
    import rasterio
    from rasterio.merge import merge
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import Resampling, transform_bounds

    if not sources:
        raise ValueError("no raster tile covers the area")
    paths = [f"/vsicurl/{s}" if str(s).startswith("http") else str(s) for s in sources]
    with rasterio.Env(**GDAL_HTTP):
        datasets = []
        try:
            for path in paths:
                datasets.append(rasterio.open(path))
            first = datasets[0]
            crs, t = first.crs or rasterio.crs.CRS.from_epsg(4326), first.transform
            left, bottom, right, top = transform_bounds("EPSG:4326", crs, *box, densify_pts=41)
            col0, col1 = math.floor((left - t.c) / t.a), math.ceil((right - t.c) / t.a)
            row0, row1 = math.floor((top - t.f) / t.e), math.ceil((bottom - t.f) / t.e)
            col1, row1 = max(col1, col0 + 1), max(row1, row0 + 1)
            snapped = (t.c + col0 * t.a, t.f + row1 * t.e, t.c + col1 * t.a, t.f + row0 * t.e)
            value = first.nodata if nodata is None else nodata
            grid = {"crs": crs, "transform": from_origin(snapped[0], snapped[3], t.a, -t.e), "width": col1 - col0, "height": row1 - row0}
            other = [d for d in datasets if d.crs is not None and d.crs != crs]
            warped = [WarpedVRT(d, resampling=Resampling.bilinear, nodata=value, **grid) for d in other]
            datasets += warped   # closed with the rest
            data, transform = merge([d for d in datasets if d not in other], bounds=snapped, res=(t.a, -t.e), nodata=value,
                                    indexes=None if bands is None else list(bands))
        finally:
            for dataset in datasets:
                dataset.close()
    return write(out, data, transform, crs, value, source=source)


def write(out: Path, data: np.ndarray, transform: Any, crs: Any, nodata: Optional[float], names: Sequence[str] = (),
          source: Optional[str] = None) -> Path:
    """Write a ``(band, row, column)`` array as a compressed GeoTIFF, complete or not at all.

    Args:
        out: Destination.
        data: The values.
        transform: Affine transform.
        crs: Coordinate system.
        nodata: Nodata value.
        names: Description of each band.
        source: Name of the source, written in the file with the pixel size (:func:`describe`).

    Returns:
        ``out``.
    """
    import rasterio

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    with rasterio.open(part, "w", driver="GTiff", count=data.shape[0], height=data.shape[1], width=data.shape[2], dtype=data.dtype,
                       crs=crs, transform=transform, nodata=nodata, compress="deflate") as dst:
        dst.write(data)
        for band, name in enumerate(names, 1):
            dst.set_band_description(band, name)
    if source:
        tag(part, source)
    part.replace(out)
    return out


def _pixel_m(src: Any) -> float:
    """Height of a pixel in metres."""
    size = abs(src.transform.e)
    return round(size * 111_320.0 if src.crs is not None and src.crs.is_geographic else size, 1)


def tag(raster: Union[str, Path], source: str) -> None:
    """Write the source and the pixel size inside a GeoTIFF.

    Args:
        raster: Path of the raster.
        source: Name of the source.
    """
    import rasterio

    with rasterio.open(raster, "r+") as dst:
        dst.update_tags(source=source, resolution_m=_pixel_m(dst))


def describe(raster: Union[str, Path]) -> Dict[str, Any]:
    """Source and resolution of a raster, to keep them beside the values read from it.

    Args:
        raster: Path of the raster.

    Returns:
        ``source`` (``None`` when the file does not say) and ``resolution_m``, the north to south size of a pixel in metres.
    """
    import rasterio

    with rasterio.open(raster) as src:
        return {"source": src.tags().get("source"), "resolution_m": _pixel_m(src)}


def _reduce(values: np.ndarray, statistic: str) -> float:
    """One statistic of the valid values."""
    if not values.size:
        return math.nan
    if statistic == "majority":
        found, count = np.unique(values, return_counts=True)
        return float(found[np.argmax(count)])
    return float(getattr(np, statistic)(values))


def sample(raster: Union[str, Path], geometries: Any, statistic: str = "mean", band: int = 1) -> pd.Series:
    """One value of a raster per geometry.

    A polygon takes the pixels whose centre is inside it. A point, a line or a polygon smaller than a pixel takes
    the pixel under its representative point.

    Args:
        raster: Path of the raster.
        geometries: GeoDataFrame or GeoSeries with a coordinate system.
        statistic: One of :data:`STATISTICS`.
        band: Band number.

    Returns:
        Values with the index of ``geometries``; NaN where the raster has no data.

    Raises:
        ValueError: Unknown statistic or geometries without a coordinate system.
    """
    import rasterio
    from rasterio.features import geometry_mask, geometry_window

    if statistic not in STATISTICS:
        raise ValueError(f"statistic must be one of {STATISTICS}, got {statistic!r}")
    if geometries.crs is None:
        raise ValueError("geometries need a coordinate system")
    out = np.full(len(geometries), np.nan)
    with rasterio.open(raster) as src:
        full = rasterio.windows.Window(0, 0, src.width, src.height)
        for i, geom in enumerate(geometries.geometry.to_crs(src.crs)):
            if geom is None or geom.is_empty:
                continue
            values = np.ma.array([])
            if "Polygon" in geom.geom_type:
                try:
                    window = geometry_window(src, [geom]).intersection(full)
                except rasterio.errors.WindowError:
                    continue
                data = src.read(band, window=window, masked=True)
                inside = geometry_mask([geom], data.shape, src.window_transform(window), invert=True)
                values = data[inside]
            if not values.size:
                point = geom.representative_point()
                row, col = src.index(point.x, point.y)
                if not (0 <= row < src.height and 0 <= col < src.width):
                    continue
                values = src.read(band, window=rasterio.windows.Window(col, row, 1, 1), masked=True).ravel()
            valid = np.ma.compressed(values).astype(float)
            out[i] = _reduce(valid[np.isfinite(valid)], statistic)
    return pd.Series(out, index=geometries.index)
