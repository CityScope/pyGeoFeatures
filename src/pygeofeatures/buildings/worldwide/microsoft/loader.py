"""Microsoft Global ML Building Footprints: GeoJSON lines, one file per country and level 9 quadkey.

Source: https://github.com/microsoft/GlobalMLBuildingFootprints (ODbL). ``dataset-links.csv`` lists the files. A height of -1 is unknown.
The files and the list are kept in the cache; delete the list to see a newer release.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Iterator, List, Optional, Union

import geopandas as gpd
import mercantile
import numpy as np
import pandas as pd
import shapely

from pygeofeatures.buildings import cache_root, standardize, true_area_m2

LINKS_URL = "https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv"
LEVEL = 9
PAUSE_S = 0.5
CHUNK = 20_000


def quadkeys(aoi: gpd.GeoDataFrame) -> List[str]:
    """Quadkeys of level :data:`LEVEL` that meet an area.

    Args:
        aoi: Area of interest.

    Returns:
        The keys, sorted.
    """
    shape = aoi.to_crs(4326).union_all()
    tiles = mercantile.tiles(*shape.bounds, zooms=LEVEL)
    return sorted(mercantile.quadkey(t) for t in tiles if shapely.box(*mercantile.bounds(t)).intersects(shape))


def _fetch(url: str, file: Path) -> Path:
    """Download ``url`` to ``file`` once."""
    import requests

    if file.is_file():
        return file
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(f"{file.name}.{os.getpid()}.part")
    time.sleep(PAUSE_S)
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with part.open("wb") as out:
            for block in r.iter_content(1 << 20):
                out.write(block)
    part.replace(file)
    return file


def _chunks(file: Path) -> Iterator[List[dict]]:
    """Features of a tile file, :data:`CHUNK` at a time."""
    with gzip.open(file, "rt", encoding="utf-8") as lines:
        chunk: List[dict] = []
        for line in lines:
            if line.strip():
                chunk.append(json.loads(line))
            if len(chunk) == CHUNK:
                yield chunk
                chunk = []
    if chunk:
        yield chunk


def parse_tile(file: Union[str, Path], box: tuple, name: str) -> gpd.GeoDataFrame:
    """The footprints of one tile file that meet a box.

    Args:
        file: Gzipped GeoJSON lines.
        box: ``(west, south, east, north)``.
        name: Prefix of ``building_id``; the row number is appended.

    Returns:
        ``building_id``, ``height_m`` (NaN where unknown) and geometry.
    """
    area, parts, row = shapely.box(*box), [], 0
    for chunk in _chunks(Path(file)):
        geometry = shapely.from_geojson([json.dumps(f["geometry"]) for f in chunk])
        height = np.array([(f.get("properties") or {}).get("height", -1) for f in chunk], float)
        keep = np.flatnonzero(shapely.intersects(geometry, area))
        parts.append(gpd.GeoDataFrame({"building_id": [f"{name}:{row + i}" for i in keep], "height_m": np.where(height > 0, height, np.nan)[keep]},
                                      geometry=geometry[keep], crs=4326))
        row += len(chunk)
    if not parts:
        return gpd.GeoDataFrame({"building_id": [], "height_m": []}, geometry=[], crs=4326)
    return pd.concat(parts, ignore_index=True)


def to_unified(b: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Footprints of :func:`parse_tile` in the unified schema.

    Args:
        b: ``building_id``, ``height_m`` and geometry.

    Returns:
        The buildings.
    """
    b = b.copy()
    b["footprint_m2"] = true_area_m2(b.geometry)
    return standardize(b, "microsoft", "*")


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None) -> gpd.GeoDataFrame:
    """Microsoft footprints that touch ``aoi``.

    Args:
        aoi: Area of interest.
        cache_dir: Cache folder; ``None`` = the package's cache.

    Returns:
        The buildings in the unified schema.
    """
    a = aoi.to_crs(4326)
    folder = cache_root(cache_dir) / "microsoft"
    links = pd.read_csv(_fetch(LINKS_URL, folder / "dataset-links.csv"), dtype={"QuadKey": str})
    wanted = links[links["QuadKey"].str.zfill(LEVEL).isin(quadkeys(a))]
    parts = []
    for key, url in zip(wanted["QuadKey"], wanted["Url"]):
        digest = hashlib.sha1(url.encode()).hexdigest()[:12]
        file = _fetch(url, folder / f"{key}_{digest}.csv.gz")
        parts.append(parse_tile(file, tuple(a.total_bounds), f"{key.zfill(LEVEL)}-{digest[:6]}"))
    parts = [p for p in parts if len(p)]
    if not parts:
        return to_unified(gpd.GeoDataFrame({"building_id": [], "height_m": []}, geometry=[], crs=4326))
    b = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326)
    return to_unified(b[b.intersects(a.union_all())].reset_index(drop=True))


__all__ = ["LINKS_URL", "LEVEL", "quadkeys", "parse_tile", "to_unified", "load"]
