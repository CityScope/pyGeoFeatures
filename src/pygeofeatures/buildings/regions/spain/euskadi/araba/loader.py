"""Álava / Araba foral cadaster INSPIRE Buildings: one province-wide zip (one GML per municipality), no API key."""
from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Optional, Union

from pygeofeatures.buildings.regions.spain._inspire_bu import load_bbox, province

if TYPE_CHECKING:
    from pathlib import Path
    import geopandas as gpd

SOURCE = "es_araba"
URL = "https://geo.araba.eus/deskargak/INSPIRE/BU/GML/25830/BU_25830_GML.zip"


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None) -> gpd.GeoDataFrame:
    """Araba / Álava cadaster buildings (INSPIRE) inside the bounding box of ``aoi``.

    Args:
        aoi: Area of interest (GeoDataFrame).
        cache_dir: Cache folder; ``None`` = the package's cache.

    Returns:
        The buildings.
    """
    return load_bbox(province(SOURCE, [URL], r"\.gml$", ["anyPoint"], cache_dir), aoi)
