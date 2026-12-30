"""One Overture type for an area, read from the public files and cached per area and release."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any, Optional, Sequence, Union

import geopandas as gpd
import pandas as pd
import shapely

from pygeofeatures.cache import folder
from pygeofeatures.clients import overture as client
from pygeofeatures.osm.areas import as_area, bounds

from .catalog import COLUMNS, flatten

#: how long the name of the newest release is kept, in seconds
RELEASE_TTL_S = 86_400


def _latest(root: Path) -> str:
    """The newest release, asked at most once a day; the last one known when the catalogue does not answer."""
    path = root / "latest.txt"
    if path.is_file() and time.time() - path.stat().st_mtime < RELEASE_TTL_S:
        return path.read_text(encoding="utf-8").strip()
    try:
        release = client.latest_release()
    except OSError:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
        raise
    path.write_text(release, encoding="utf-8")
    return release


def _index(root: Path, release: str) -> pd.DataFrame:
    """The list of files of a release, downloaded once."""
    path = root / release / "files.pkl"
    if path.is_file():
        return pd.read_pickle(path)
    index = client.file_index(release)
    _write(index, path)
    return index


def _write(table: pd.DataFrame, path: Path) -> None:
    """Pickle to a temporary name, then rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    table.to_pickle(part, compression=None)
    part.replace(path)


def load(kind: str, aoi: Any, columns: Optional[Sequence[str]] = None, cache_dir: Optional[Union[str, Path]] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """The features of one Overture type that touch an area.

    Args:
        kind: One of :data:`pygeofeatures.overture.KINDS`.
        aoi: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        columns: Schema columns besides ``id`` and the geometry; ``None`` = the defaults of the type.
        cache_dir: Folder of the cache; ``None`` = the package cache.
        release: Release name; ``None`` = the newest.

    Returns:
        GeoDataFrame (EPSG:4326) with ``id`` and the flattened columns (:func:`pygeofeatures.overture.catalog.flatten`).

    Raises:
        ValueError: Unknown type.
    """
    if kind not in COLUMNS:
        raise ValueError(f"kind must be one of {tuple(COLUMNS)}, got {kind!r}")
    root = folder("overture", cache_dir)
    release = release or _latest(root)
    wanted = ["id", *(c for c in (COLUMNS[kind] if columns is None else columns) if c not in ("id", "geometry"))]
    shape = as_area(aoi).union_all()
    key = hashlib.md5(shapely.to_wkb(shape) + ",".join(wanted).encode()).hexdigest()[:16]
    path = root / release / f"{kind}_{key}.pkl"
    if path.is_file():
        return pd.read_pickle(path)
    table = client.read(kind, bounds(aoi), wanted, release, _index(root, release))
    shapely.prepare(shape)
    table = flatten(table[shapely.intersects(shape, table.geometry.values)].reset_index(drop=True))
    table.attrs = {}
    _write(table, path)
    return table
