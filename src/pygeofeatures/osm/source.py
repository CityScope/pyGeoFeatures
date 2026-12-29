"""Chooses the source of a request for features of an area.

1. An extract on disk that covers the area.
2. Else, for a very small area, Overpass.
3. Else the smallest Geofabrik extract, downloaded.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .areas import area_km2, as_area
from .extracts import local_extract

#: without an extract on disk, areas (bounding box) below this are asked to Overpass
OVERPASS_MAX_KM2 = 4.0


@dataclass(frozen=True)
class Source:
    """Where features come from.

    Attributes:
        kind: ``"extract"``, ``"overpass"`` or ``"download"``.
        path: The ``.osm.pbf`` on disk, for ``"extract"``.
    """

    kind: str
    path: Optional[str] = None


def choose_source(area: Any, output_folder: Optional[str] = None, overpass_max_km2: float = OVERPASS_MAX_KM2) -> Source:
    """The source for an area.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        output_folder: Folder of the extracts; None = the ``osm`` cache folder.
        overpass_max_km2: Largest bounding box asked to Overpass, in km2; 0 never asks.

    Returns:
        The source.
    """
    path = local_extract(as_area(area), output_folder)
    if path:
        return Source("extract", path)
    return Source("overpass" if area_km2(area) < overpass_max_km2 else "download")
