"""The forms an area can take: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import shapely
from pyproj import Geod

_GEOD = Geod(ellps="WGS84")


def as_area(area: Any) -> gpd.GeoDataFrame:
    """Any of the forms of an area `load_features` takes, as a GeoDataFrame in EPSG:4326."""
    if isinstance(area, gpd.GeoSeries):
        area = area.to_frame("geometry")
    if isinstance(area, gpd.GeoDataFrame):
        return area.to_crs(4326)
    return gpd.GeoDataFrame(geometry=[area if hasattr(area, "bounds") else shapely.box(*area)], crs=4326)


def bounds(area: Any) -> Optional[tuple]:
    """``(west, south, east, north)`` of a GeoDataFrame / GeoSeries, a geometry in EPSG:4326 or four numbers."""
    if area is None:
        return None
    if hasattr(area, "to_crs"):
        area = area.to_crs(4326).total_bounds
    elif hasattr(area, "bounds"):
        area = area.bounds
    return tuple(float(v) for v in area)


def area_km2(area: Any) -> float:
    """Area of the bounding box of an area.

    Args:
        area: Any form of an area.

    Returns:
        Size in km2.
    """
    box = shapely.box(*bounds(area))
    return abs(_GEOD.geometry_area_perimeter(box)[0]) / 1e6
