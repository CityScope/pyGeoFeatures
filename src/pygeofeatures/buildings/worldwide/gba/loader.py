"""GlobalBuildingAtlas buildings (pygeofeatures.buildings.worldwide.gba) mapped onto the unified cadaster schema."""
from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Optional, Union

import geopandas as gpd

from pygeofeatures.buildings import standardize

if TYPE_CHECKING:
    from pathlib import Path


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None, fill: bool = True,
         whole_tiles: bool = True) -> gpd.GeoDataFrame:
    """Global Building Atlas buildings (heights filled unless ``fill`` is false) inside ``aoi``, in the unified schema.

    Args:
        aoi: Area of interest (GeoDataFrame).
        cache_dir: Cache folder; ``None`` = the package's cache.
        fill: Give a height to buildings without one (``fill_heights``); ``False`` leaves it null.
        whole_tiles: Download the tiles (several GB each, then any area of them is fast); ``False`` reads only the area (``read_area``).

    Returns:
        The buildings.
    """
    from pygeofeatures.buildings.worldwide import gba

    b = gba.load_buildings(aoi, cache_dir=cache_dir) if whole_tiles else gba.read_area(aoi, cache_dir=cache_dir)
    if fill:
        b = gba.fill_heights(b)
    b = b.rename(columns={"height": "height_m"})
    b["building_id"] = b["source"].astype(str) + ":" + b["id"].astype(str)
    b["built_area_m2"] = None    # standardize: footprint x max(height / 3, 1)
    return standardize(b.drop(columns=["source"]), "gba", "*")
