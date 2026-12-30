"""Streets and paths of OpenStreetMap as lines."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import shapely

from .....osm import load_features, tag_columns
from .loader import HIGHWAYS


def load_lines(aoi: Any, pbf: Optional[str] = None, cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The streets and paths that touch an area (motorways left out).

    Args:
        aoi: Any form of an area.
        pbf: ``.osm.pbf`` file; None chooses the source (`pygeofeatures.osm.choose_source`).
        cache_dir: Folder of the extracts and answers; None = the ``osm`` cache.

    Returns:
        ``highway``, ``name`` and lines (EPSG:4326).
    """
    found = tag_columns(load_features({"highway": list(HIGHWAYS)}, aoi, pbf, elements=("way",), output_folder=cache_dir))
    lines = shapely.from_wkb(found["geometry"].to_numpy())
    areas = shapely.get_dimensions(lines) == 2
    lines[areas] = shapely.boundary(lines[areas])
    data = {c: found[c].to_list() if c in found.columns else [None] * len(found) for c in ("highway", "name")}
    return gpd.GeoDataFrame(data, geometry=lines, crs=4326)
