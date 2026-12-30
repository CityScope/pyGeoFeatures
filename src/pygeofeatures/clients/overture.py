"""Overture Maps (buildings, land use, land, water ...) read for one area from the public GeoParquet files, without downloading them.

Technical aspects:
    Overture publishes one release a month as GeoParquet on a public bucket; only the last releases stay online, so the release is looked up
    in the STAC catalogue (``https://stac.overturemaps.org/catalog.json``, field ``latest``). ``<release>/collections.parquet`` lists every file
    with its box, which gives the files that meet the area; :mod:`pygeofeatures.clients.remote_geoparquet` then reads the row groups that do.
    No key. Licence: ODbL 1.0 for buildings and the base theme (OpenStreetMap contributors, Overture Maps Foundation); each row names its source.
"""
from __future__ import annotations

import io
from typing import List, Mapping, Optional, Sequence

import geopandas as gpd
import pandas as pd

from pygeofeatures.clients.remote_geoparquet import read_bbox

STAC = "https://stac.overturemaps.org"


def _get(url: str) -> bytes:
    import requests

    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return r.content


def latest_release() -> str:
    """The newest release online, e.g. ``"2026-12-16.0"``."""
    import json

    return json.loads(_get(f"{STAC}/catalog.json"))["latest"]


def file_index(release: Optional[str] = None) -> pd.DataFrame:
    """Every file of a release: ``type`` (``building``, ``land_use`` ...), ``url``, ``rows`` and its box ``xmin, ymin, xmax, ymax``.

    Args:
        release: Release name; ``None`` = the newest.

    Returns:
        One row per file.
    """
    return parse_index(_get(f"{STAC}/{release or latest_release()}/collections.parquet"))


def parse_index(content: bytes) -> pd.DataFrame:
    """The table of :func:`file_index` from the bytes of ``collections.parquet``.

    Args:
        content: The parquet file.

    Returns:
        One row per file.
    """
    import pyarrow.parquet as pq

    t = pq.read_table(io.BytesIO(content), columns=["collection", "num_rows", "bbox", "assets"]).to_pylist()
    return pd.DataFrame([{"type": r["collection"], "url": r["assets"]["aws"]["href"], "rows": r["num_rows"], **{k: r["bbox"][k] for k in ("xmin", "ymin", "xmax", "ymax")}} for r in t])


def read(kind: str, bbox: Sequence[float], columns: Sequence[str], release: Optional[str] = None, index: Optional[pd.DataFrame] = None,
         only: Optional[Mapping[str, Sequence[str]]] = None) -> gpd.GeoDataFrame:
    """The features of one Overture type that meet a box.

    Args:
        kind: Overture type: ``building``, ``land_use``, ``land``, ``water`` ...
        bbox: west, south, east, north in degrees.
        columns: Columns besides the geometry (see https://docs.overturemaps.org/schema/).
        release: Release name; ``None`` = the newest.
        index: Result of :func:`file_index` to use again for several types.
        only: Wanted values of text columns, e.g. ``{"country": ["AM"], "subtype": ["county"]}``; fewer bytes are read.

    Returns:
        GeoDataFrame (EPSG:4326).
    """
    ix = file_index(release) if index is None else index
    w, s, e, n = bbox
    ix = ix[(ix["type"] == kind) & (ix["xmin"] <= e) & (ix["xmax"] >= w) & (ix["ymin"] <= n) & (ix["ymax"] >= s)]
    parts: List[gpd.GeoDataFrame] = [read_bbox(u, bbox, columns, 4326, only=only) for u in ix["url"]]
    cost = sum(p.attrs["bytes_read"] for p in parts)
    parts = [p for p in parts if len(p)] or parts[:1]
    out = pd.concat(parts, ignore_index=True) if parts else gpd.GeoDataFrame({c: [] for c in columns}, geometry=[], crs=4326)
    out.attrs["bytes_read"] = cost
    return out


def first_source(sources: Optional[list]) -> Optional[str]:
    """Name of the dataset a row's geometry comes from (``OpenStreetMap``, ``Microsoft ML Buildings`` ...), from its ``sources`` list."""
    return next((s.get("dataset") for s in sources), None) if sources is not None and len(sources) else None


__all__ = ["STAC", "latest_release", "file_index", "parse_index", "read", "first_source"]
