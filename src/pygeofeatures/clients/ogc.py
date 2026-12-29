"""Small readers of the standard geographic web services: WFS 2.0, OGC API Features and ArcGIS REST, always limited to a bounding box.

A national layer is never downloaded: every function asks for the features that meet a box and follows the pages of the answer with a pause between them.
Used by the French (Géoplateforme), Dutch (PDOK) and Belgian (regional) loaders.

    from pygeofeatures.clients import ogc
    g = ogc.wfs("https://data.geopf.fr/wfs/ows", "STATISTICALUNITS.IRIS:contours_iris", bbox=(2.35, 48.85, 2.36, 48.86), page=5000)
"""
from __future__ import annotations

import json
import time
from typing import Iterable, Optional, Sequence

import geopandas as gpd
import pandas as pd
import requests

#: generic, without any personal or project detail
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}
PAUSE = 0.5   # seconds before every request


def bbox_of(aoi: gpd.GeoDataFrame, crs: int = 4326) -> tuple:
    """Bounds of an area (west, south, east, north) in ``crs``."""
    return tuple(float(v) for v in aoi.to_crs(crs).total_bounds)


def get_json(url: str, params: Optional[dict] = None, tries: int = 4, timeout: int = 120) -> dict:
    """GET a JSON document with a pause, retrying when the server is busy (429, 5xx).

    Args:
        url: Address.
        params: Query parameters.
        tries: Attempts.
        timeout: Seconds per attempt.

    Returns:
        The parsed answer.

    Raises:
        RuntimeError: If the server answers with something that is not JSON (an XML exception, an error page) or stays busy.
    """
    last = ""
    for k in range(tries):
        time.sleep(PAUSE + 4 * k)
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout) as e:
            last = str(e)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            continue
        r.raise_for_status()
        try:
            return r.json()
        except json.JSONDecodeError:
            raise RuntimeError(f"{r.url} did not answer with JSON: {r.text[:300]!r}") from None
    raise RuntimeError(f"{url}: no answer after {tries} attempts ({last})")


def _frame(features: list, crs: int) -> gpd.GeoDataFrame:
    if not features:
        return gpd.GeoDataFrame({"geometry": []}, geometry="geometry", crs=crs)
    g = gpd.GeoDataFrame.from_features(features, crs=crs)
    g["feature_id"] = [f.get("id") for f in features]
    return g


def _unique(features: Iterable[dict]) -> list:
    """Features without repeats (a server can repeat one at a page border)."""
    seen, out = set(), []
    for f in features:
        i = f.get("id")
        if i is not None and i in seen:
            continue
        seen.add(i)
        out.append(f)
    return out


def wfs(url: str, typename: str, bbox: Sequence[float], page: int = 1000, max_features: Optional[int] = None, crs: int = 4326, latlon: bool = True,
        sort_by: Optional[str] = None, extra: Optional[dict] = None) -> gpd.GeoDataFrame:
    """Features of a WFS 2.0 layer that meet a box.

    Args:
        url: Service address.
        typename: Layer.
        bbox: West, south, east, north in ``crs``.
        page: Features per request (at most what the server allows, or pages would be cut without notice).
        max_features: Stop after this many.
        crs: EPSG code of the box and of the answer.
        latlon: The box is written south, west, north, east with the ``urn:`` name of the CRS (the WFS 2.0 rule for 4326); False = west, south, east, north.
        sort_by: Attribute that orders the pages (needed by servers without a primary key).
        extra: Further parameters.

    Returns:
        GeoDataFrame in ``crs`` with the layer's own columns and ``feature_id``.
    """
    w, s, e, n = bbox
    box = f"{s},{w},{n},{e},urn:ogc:def:crs:EPSG::{crs}" if latlon else f"{w},{s},{e},{n},EPSG:{crs}"
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typenames": typename, "outputFormat": "application/json", "srsName": f"EPSG:{crs}",
              "bbox": box, **({"sortBy": sort_by} if sort_by else {}), **(extra or {})}
    out: list = []
    start = 0
    while True:
        n_ask = page if max_features is None else min(page, max_features - len(out))
        d = get_json(url, {**params, "count": n_ask, "startIndex": start})
        part = d["features"]
        out += part
        start += len(part)
        if len(part) < n_ask or (max_features is not None and len(out) >= max_features):
            return _frame(_unique(out), crs)


def ogc_items(collection_url: str, bbox: Sequence[float], page: int = 1000, max_features: Optional[int] = None, extra: Optional[dict] = None) -> gpd.GeoDataFrame:
    """Features of an OGC API collection that meet a box, following the ``next`` links.

    Args:
        collection_url: ``.../collections/<id>``.
        bbox: West, south, east, north in degrees.
        page: Features per request.
        max_features: Stop after this many.
        extra: Further query parameters.

    Returns:
        GeoDataFrame, EPSG:4326, with the collection's own columns and ``feature_id``.
    """
    url: Optional[str] = f"{collection_url}/items"
    params: Optional[dict] = {"f": "json", "limit": page if max_features is None else min(page, max_features), "bbox": ",".join(str(v) for v in bbox), **(extra or {})}
    out: list = []
    while url:
        d = get_json(url, params)
        out += d["features"]
        if max_features is not None and len(out) >= max_features:
            out = out[:max_features]
            break
        url, params = next((x["href"] for x in d.get("links", []) if x.get("rel") == "next"), None), None
    return _frame(_unique(out), 4326)


def arcgis_layer(layer_url: str, bbox: Sequence[float], page: int = 1000, max_features: Optional[int] = None, where: str = "1=1") -> gpd.GeoDataFrame:
    """Features of an ArcGIS REST layer that meet a box.

    Args:
        layer_url: ``.../MapServer/<layer>``.
        bbox: West, south, east, north in degrees.
        page: Features per request (the layer's ``maxRecordCount`` at most).
        max_features: Stop after this many.
        where: Attribute filter.

    Returns:
        GeoDataFrame, EPSG:4326, with the layer's own columns and ``feature_id``.
    """
    out: list = []
    while True:
        n_ask = page if max_features is None else min(page, max_features - len(out))
        d = get_json(f"{layer_url}/query", {"where": where, "geometry": ",".join(str(v) for v in bbox), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
                                            "outFields": "*", "f": "geojson", "resultRecordCount": n_ask, "resultOffset": len(out)})
        if "error" in d:
            raise RuntimeError(f"{layer_url}: {d['error']}")
        out += d["features"]
        if len(d["features"]) < n_ask or (max_features is not None and len(out) >= max_features):
            return _frame(_unique(out), 4326)


def within(gdf: gpd.GeoDataFrame, aoi: Optional[gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """The features that intersect the area itself (a service only answers for its box)."""
    if aoi is None or gdf.empty:
        return gdf.reset_index(drop=True)
    return gdf[gdf.intersects(aoi.to_crs(gdf.crs).union_all())].reset_index(drop=True)


def concat(parts: list, crs: int = 4326) -> gpd.GeoDataFrame:
    """Frames stacked, empty ones left out."""
    full = [p for p in parts if len(p)]
    return gpd.GeoDataFrame(pd.concat(full, ignore_index=True), geometry="geometry", crs=crs) if full else _frame([], crs)


__all__ = ["HEADERS", "arcgis_layer", "bbox_of", "concat", "get_json", "ogc_items", "wfs", "within"]
