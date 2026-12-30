"""Overture Maps buildings mapped onto the unified cadaster schema.

Overture joins footprints of OpenStreetMap, Microsoft, Google, Esri and others. Use, floors and height are present only where the underlying
source has them. The column ``source_dataset`` names the dataset of each row.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Union

import geopandas as gpd
import pandas as pd

from pygeofeatures.buildings import standardize, true_area_m2
from pygeofeatures.clients import overture

COLUMNS = ("id", "height", "num_floors", "num_floors_underground", "subtype", "class", "sources")
USE_MAP = json.loads((Path(__file__).parent / "schema.json").read_text(encoding="utf-8"))["use_map"]


def to_unified(b: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Overture buildings in the unified schema.

    Args:
        b: Rows with :data:`COLUMNS` and the footprint.

    Returns:
        The buildings, one row each, with ``source_dataset``.
    """
    b = b.rename(columns={"id": "building_id", "height": "height_m", "num_floors": "floors_above", "num_floors_underground": "floors_below"})
    b["footprint_m2"] = true_area_m2(b.geometry)
    b["use_class"] = b["subtype"].map(USE_MAP).where(b["class"] != "office", "office")
    b["use_original"] = b["subtype"].where(b["class"].isna(), b["subtype"].astype(str) + ":" + b["class"].astype(str))
    for c in ("height_m", "floors_above", "floors_below"):
        b[c] = pd.to_numeric(b[c], errors="coerce")
    out = standardize(b, "overture", "*")
    out["source_dataset"] = [overture.first_source(s) for s in b["sources"]]
    return out


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """Overture buildings that touch ``aoi``, read by byte ranges from the public files.

    Args:
        aoi: Area of interest.
        cache_dir: Not used (``buildings.load`` keeps the answer per area).
        release: Overture release; ``None`` = the newest.

    Returns:
        The buildings in the unified schema, with ``source_dataset``.
    """
    a = aoi.to_crs(4326)
    b = overture.read("building", a.total_bounds, COLUMNS, release)
    return to_unified(b[b.intersects(a.union_all())].reset_index(drop=True))


__all__ = ["COLUMNS", "USE_MAP", "to_unified", "load"]
