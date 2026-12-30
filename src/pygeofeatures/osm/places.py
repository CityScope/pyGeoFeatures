"""The boundary of a named place: Nominatim, else the administrative area of an OSM extract."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional, Union

import geopandas as gpd
from geohierarchy.geocoding import _nominatim_get, get_city_geometry   # requests throttled to one per second

from .features import admin_boundary


def admin_polygon(query: str, cache_dir: Union[str, Path], limit: int = 10, retries: int = 4) -> gpd.GeoDataFrame:
    """The boundary polygon of a place: Nominatim, else the OSM extract. A point answer is never used.

    Args:
        query: Place name.
        cache_dir: Folder the boundary is kept in, so it is always the same.
        limit: Answers requested per search.
        retries: Searches before the OSM extract is tried.

    Returns:
        One row with ``display_name`` and the geometry (EPSG:4326).

    Raises:
        ValueError: No boundary polygon is found.
    """
    cache_dir = Path(cache_dir)
    try:
        return get_city_geometry(query, cache_dir=cache_dir, limit=limit, attempts=retries)
    except (ValueError, RuntimeError) as exc:
        gdf = _extract_polygon(query)
        if gdf is None:
            raise exc
        cache_dir.mkdir(parents=True, exist_ok=True)
        gdf.to_file(cache_dir / (hashlib.sha1(query.encode("utf-8")).hexdigest()[:16] + ".geojson"), driver="GeoJSON")
        return gdf


def _extract_polygon(query: str) -> Optional[gpd.GeoDataFrame]:
    """The OSM-extract admin area (level 8, else 7 / 9) with the name of a point-only place, or None."""
    try:
        hit = _nominatim_get("search", {"q": query, "format": "jsonv2", "limit": 1}).json()
        if not hit:
            return None
        found = admin_boundary(float(hit[0]["lat"]), float(hit[0]["lon"]), hit[0]["display_name"].split(",")[0])
    except Exception:  # noqa: BLE001 -- the caller raises its own error
        return None
    if found is None:
        return None
    return found.assign(display_name=[f"{n} (OSM relation {i})" for n, i in zip(found["name"], found["osm_id"])])[["display_name", "geometry"]]
