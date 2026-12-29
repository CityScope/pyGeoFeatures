"""Features of an ArcGIS REST layer (FeatureServer or MapServer) that touch an area of interest."""
from __future__ import annotations
from typing import Any

import hashlib
from pathlib import Path
from typing import Optional, Sequence

import geopandas as gpd
import pandas as pd

from pygeofeatures.clients.http import request


def touching(gdf: gpd.GeoDataFrame, aoi: Optional[gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """The rows of ``gdf`` that share an area with ``aoi`` (all of them without one)."""
    if aoi is None or gdf.empty:
        return gdf.reset_index(drop=True)
    a = aoi.to_crs(4326).geometry.make_valid().union_all()
    hit = gdf.geometry.intersects(a) & ~gdf.geometry.touches(a)
    return gdf[hit].reset_index(drop=True)


def query(url: str, aoi: Optional[gpd.GeoDataFrame] = None, where: str = "1=1", fields: Sequence[str] = ("*",), geometry: bool = True,
          page: int = 1000, limit: Optional[int] = None) -> gpd.GeoDataFrame:
    """Features of a layer, in pages, in EPSG:4326.

    Args:
        url: Layer address (``.../FeatureServer/0``).
        aoi: Area of interest: only features that meet its bounding box are requested, and only those that share an area with it are returned.
        where: SQL filter.
        fields: Fields to return.
        geometry: Return the polygons (without them, a table with an empty geometry column; the ``aoi`` filter is then the bounding box).
        page: Features per request.
        limit: Stop after this many features.

    Returns:
        GeoDataFrame with the fields.

    Raises:
        RuntimeError: When the service answers with an error.
    """
    params = {"where": where, "outFields": ",".join(fields), "returnGeometry": str(geometry).lower(), "outSR": 4326, "f": "geojson"}
    if aoi is not None:
        w, s, e, n = aoi.to_crs(4326).total_bounds
        params.update(geometry=f"{w},{s},{e},{n}", geometryType="esriGeometryEnvelope", inSR=4326, spatialRel="esriSpatialRelIntersects")
    rows: list[dict] = []
    while True:
        size = page if limit is None else min(page, limit - len(rows))
        j = request(f"{url}/query", {**params, "resultOffset": len(rows), "resultRecordCount": size}).json()
        if "error" in j:
            raise RuntimeError(f"{url}: {j['error']}")
        got = j.get("features", [])
        rows += got
        more = j.get("exceededTransferLimit") or (j.get("properties") or {}).get("exceededTransferLimit")
        if not got or not more or (limit is not None and len(rows) >= limit):
            break
    if not rows:
        return gpd.GeoDataFrame({f: [] for f in fields if f != "*"}, geometry=[], crs=4326)
    if not geometry:
        return gpd.GeoDataFrame(pd.DataFrame([r["properties"] for r in rows]), geometry=[None] * len(rows), crs=4326)
    return touching(gpd.GeoDataFrame.from_features(rows, crs=4326), aoi)


def cached_query(path: Path, url: str, aoi: Optional[gpd.GeoDataFrame] = None, **kwargs: Any) -> gpd.GeoDataFrame:
    """:func:`query` kept as a parquet file per area in the folder ``path``."""
    key = "all" if aoi is None else hashlib.sha1(aoi.to_crs(4326).union_all().wkb).hexdigest()[:12]
    f = Path(path) / f"{key}.parquet"
    if f.is_file():
        return gpd.read_parquet(f)
    g = query(url, aoi, **kwargs)
    f.parent.mkdir(parents=True, exist_ok=True)
    g.to_parquet(f)
    return g
