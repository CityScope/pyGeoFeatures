"""Building heights of OpenStreetMap (``height``, ``building:levels``), and the correction of another source's heights with them.

GlobalBuildingAtlas reads heights against a terrain surface that follows the slopes, so they are far too low in deep valleys (Andorra: a median of 0.35 of the OpenStreetMap height). Where OpenStreetMap
gives a height or floors it is used; elsewhere the height of the source is scaled by the median ratio of the nearest buildings that have both, so a dense tall centre is scaled more than its outskirts.
"""
from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Union

import geopandas as gpd
import numpy as np

from pygeofeatures.buildings.floors import FLOOR_HEIGHT_M

if TYPE_CHECKING:
    from pathlib import Path

MAX_HEIGHT_M = 60.0
K_NEAR = 15              # buildings with both heights a ratio is taken from
RATIO = (1.0, 6.0)       # bounds of the ratio


def load(pbf: Union[str, Path]) -> gpd.GeoDataFrame:
    """Building areas of an OSM extract with their ``height`` / ``building:levels`` in metres (``osm_height_m``, NaN when untagged)."""
    import osmium
    import pandas as pd
    import shapely.wkb as wkb

    wf = osmium.geom.WKBFactory()
    rows = []
    for o in osmium.FileProcessor(str(pbf)).with_areas().with_filter(osmium.filter.KeyFilter("building")):
        if not o.is_area():
            continue
        h = pd.to_numeric(pd.Series([o.tags.get("height", "")]).str.extract(r"([\d.]+)")[0], errors="coerce").iloc[0]
        lv = pd.to_numeric(pd.Series([o.tags.get("building:levels", "")]).str.extract(r"([\d.]+)")[0], errors="coerce").iloc[0]
        m = h if h == h and h > 0 else (lv * FLOOR_HEIGHT_M if lv == lv and lv > 0 else float("nan"))
        try:
            rows.append((m, wkb.loads(wf.create_multipolygon(o), hex=True)))
        except Exception:  # noqa: BLE001 - a broken OSM area
            continue
    return gpd.GeoDataFrame(rows, columns=["osm_height_m", "geometry"], crs=4326)


def correct_heights(b: gpd.GeoDataFrame, osm: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Heights from OpenStreetMap where tagged, else the height of ``b`` times the local median ratio (``height_source``: osm | atlas_scaled; ``height_atlas_m`` keeps the original).

    Args:
        b: Buildings with ``height_m``.
        osm: :func:`load` of the area's extract.
    """
    from scipy.spatial import cKDTree

    b = b.copy()
    pts = gpd.GeoDataFrame(geometry=b.geometry.representative_point(), crs=b.crs).to_crs(osm.crs)
    j = gpd.sjoin(pts, osm[osm["osm_height_m"].notna()][["osm_height_m", "geometry"]], predicate="within", how="left")
    j = j[~j.index.duplicated(keep="first")]
    osm_h = j["osm_height_m"].reindex(b.index).to_numpy(dtype=float)
    atlas = b["height_m"].to_numpy(dtype=float)
    known = np.isfinite(osm_h) & np.isfinite(atlas) & (atlas > 0)
    xy = np.column_stack([pts.to_crs(3035).geometry.x, pts.to_crs(3035).geometry.y])
    ratio = np.ones(len(b))
    if known.sum() >= K_NEAR:
        tree = cKDTree(xy[known])
        r = osm_h[known] / atlas[known]
        _, ix = tree.query(xy, k=K_NEAR)
        ratio = np.clip(np.median(r[ix], axis=1), *RATIO)
    new = np.where(np.isfinite(osm_h), osm_h, np.where(np.isfinite(atlas), atlas * ratio, np.nan))
    b["height_atlas_m"] = atlas
    b["height_m"] = np.clip(new, 0.0, MAX_HEIGHT_M)
    b["height_source"] = np.where(np.isfinite(osm_h), "osm", "atlas_scaled")
    return b
