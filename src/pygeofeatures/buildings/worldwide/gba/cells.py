"""The H3 cells with a built area in them: every cell a GlobalBuildingAtlas footprint touches, not only the cell of its centre.

    from pygeofeatures.buildings.worldwide import gba
    cells = gba.built_cells((-4.0, 40.2, -3.4, 40.7), 11)          # sorted uint64

A 5-degree tile is read once, in parallel pieces, and its cells are kept in ``gba/_cells/<tile>_res<r>.npy`` of the cache; every later area takes them from there.
"""
from __future__ import annotations
from typing import Any, Optional, Union

import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Tuple

import numpy as np

from pygeofeatures.buildings.worldwide.gba.footprints import _gba_dir, download_tiles, tile_paths, tiles_for_bbox

CHUNK = 1 << 26          # bytes of a GeoJSON file (one feature per line) read by one task
EARTH = 6378137.0


def cells_of_polygons(geom_3857: Any, resolution: int) -> np.ndarray:
    """Unique H3 cells (uint64) that Web-Mercator polygons touch."""
    import pyarrow as pa
    import shapely
    from h3ronpy import ContainmentMode
    from h3ronpy.vector import wkb_to_cells

    geom = np.asarray(geom_3857)
    geom = geom[~(shapely.is_missing(geom) | shapely.is_empty(geom))]
    if not len(geom):
        return np.zeros(0, np.uint64)
    lonlat = shapely.transform(geom, lambda p: np.c_[np.degrees(p[:, 0] / EARTH), np.degrees(2 * np.arctan(np.exp(p[:, 1] / EARTH)) - np.pi / 2)])
    cells = wkb_to_cells(pa.array(shapely.to_wkb(lonlat), pa.binary()), resolution, containment_mode=ContainmentMode.IntersectsBoundary, flatten=True)
    return np.unique(np.asarray(pa.array(cells).to_numpy(zero_copy_only=False), dtype=np.uint64))


def _piece(job: Tuple[str, int, int]) -> np.ndarray:
    """Cells of the features whose line starts in ``[start, start + CHUNK)`` of a file."""
    import shapely

    path, start, resolution = job
    with open(path, "rb") as f:
        if start:
            f.seek(start - 1)
            f.readline()                      # the line that started in the piece before
        lines = f.readlines(max(start + CHUNK - f.tell(), 1)) if f.tell() < start + CHUNK else []
    text = []
    for ln in lines:
        i = ln.find(b'"geometry"')
        if i >= 0:
            a, b = ln.find(b"{", i), ln.rfind(b"]")
            if 0 <= a < b:
                text.append((ln[a:b + 1] + b"}").decode())
    return cells_of_polygons(shapely.from_geojson(text, on_invalid="ignore"), resolution) if text else np.zeros(0, np.uint64)


def tile_cells(tile: str, continent: str, resolution: int, cache_dir: Optional[Union[str, Path]] = None, workers: int = 8) -> np.ndarray:
    """Every cell of ``resolution`` a footprint of the tile touches (cached)."""
    out = _gba_dir(cache_dir) / "_cells" / f"{tile}_res{resolution}.npy"
    if out.is_file():
        return np.load(out)
    files = [p for p in tile_paths(tile, continent, cache_dir)[:2] if Path(p).is_file()]
    jobs = [(str(p), s, resolution) for p in files for s in range(0, os.path.getsize(p), CHUNK)]
    with ProcessPoolExecutor(workers) as ex:
        cells = np.unique(np.concatenate([np.zeros(0, np.uint64), *ex.map(_piece, jobs)]))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(f".{os.getpid()}.npy")
    np.save(tmp, cells)
    os.replace(tmp, out)
    return cells


def built_cells(bbox: Tuple[float, float, float, float], resolution: int = 11, cache_dir: Optional[Union[str, Path]] = None, workers: int = 8) -> np.ndarray:
    """Sorted H3 cells (uint64) with a built area in them whose centre lies in a WGS84 box.

    Args:
        bbox: ``(west, south, east, north)``.
        resolution: H3 resolution.
        cache_dir: Cache folder; ``None`` = the package's cache.
        workers: Processes that read a tile not in the cache yet.
    """
    from h3ronpy.vector import cells_to_coordinates

    parts = []
    for tile, continent in download_tiles(tiles_for_bbox(*bbox), cache_dir):
        c = tile_cells(tile, continent, resolution, cache_dir, workers)
        if len(c):
            ll = cells_to_coordinates(c)
            lat, lon = (np.asarray(ll.column(k) if hasattr(ll, "column") else ll[k], float) for k in ("lat", "lng"))
            parts.append(c[(lon >= bbox[0]) & (lon <= bbox[2]) & (lat >= bbox[1]) & (lat <= bbox[3])])
    return np.unique(np.concatenate([np.zeros(0, np.uint64), *parts]))
