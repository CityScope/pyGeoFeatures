"""Roads of an area from OpenStreetMap, with the dates in their tags."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import shapely

from ....osm import load_features
from ...osm_tags import PREFIXES, osm_dates

_TYPES = ("motorway", "trunk", "primary", "secondary", "tertiary")
#: values of ``highway`` read as roads
HIGHWAYS = [*_TYPES, *(f"{t}_link" for t in _TYPES), "unclassified", "residential", "living_street", "service", "pedestrian", "busway", "road"]
_COLUMNS = ("name", "highway", "start_date", "end_date", "bound", "source", "source_id", "disused")


def load_osm_roads(area: Any, pbf: Union[str, Path, None] = None, output_folder: Optional[str] = None) -> gpd.GeoDataFrame:
    """All the roads of an area, dated or not.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        pbf: See `pygeofeatures.osm.load_features`.
        output_folder: See `pygeofeatures.osm.load_features`.

    Returns:
        ``name``, ``highway``, ``start_date``, ``end_date``, ``bound``, ``source``, ``source_id``, ``disused`` and the geometry (EPSG:4326).
    """
    groups = [{prefix + "highway": HIGHWAYS} for prefix in ("", *PREFIXES)]
    found = load_features(groups, area, pbf, elements=("way",), output_folder=output_folder)
    rows, geometry = [], []
    for osm_id, text, wkb in found.select("osm_id", "tags", "geometry").iter_rows():
        tags = json.loads(text)
        rows.append({"name": tags.get("name"), "highway": tags.get("highway"), "source_id": f"way/{osm_id}", "disused": "highway" not in tags, **osm_dates(tags)})
        geometry.append(shapely.from_wkb(wkb))
    data = {c: gpd.pd.Series([r[c] for r in rows], dtype=bool if c == "disused" else object) for c in _COLUMNS}
    return gpd.GeoDataFrame(data, geometry=gpd.GeoSeries(geometry, crs=4326))
