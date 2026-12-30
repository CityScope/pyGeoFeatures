"""OpenStreetMap buildings (ways and relations with a ``building`` tag) mapped onto the unified cadaster schema.

Height, levels, use and date are those somebody mapped. A tag that cannot be read without guessing is left unknown.
Tags: https://wiki.openstreetmap.org/wiki/Key:building
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional, Union

import geopandas as gpd
import numpy as np
import polars as pl
import shapely

from pygeofeatures.buildings import standardize, true_area_m2
from pygeofeatures.osm import load_features

USE_MAP = json.loads((Path(__file__).parent / "schema.json").read_text(encoding="utf-8"))["use_map"]
FOOT_M = 0.3048
_NUMBER = r"(\d+(?:[.,]\d+)?)"
_HEIGHT = re.compile(rf"^{_NUMBER}\s*(m|meters?|metres?|ft|feet|')?$", re.IGNORECASE)
_FEET_INCHES = re.compile(r"""^(\d+)'\s*(\d+(?:\.\d+)?)"$""")
_DATE = re.compile(r"^(\d{4})(-\d{2}(-\d{2})?)?$")


def parse_height(text: Optional[str]) -> float:
    """Metres from a ``height`` tag such as ``"12"``, ``"12 m"``, ``"12,5"``, ``"40 ft"`` or ``12'6"``.

    Args:
        text: Value of the tag.

    Returns:
        Height in metres; NaN when missing, not positive or not readable.
    """
    text = (text or "").strip()
    if m := _FEET_INCHES.match(text):
        value = (float(m[1]) + float(m[2]) / 12) * FOOT_M
    elif m := _HEIGHT.match(text):
        value = float(m[1].replace(",", ".")) * (FOOT_M if (m[2] or "").lower() in ("ft", "feet", "'") else 1.0)
    else:
        return np.nan
    return value if value > 0 else np.nan


def parse_count(text: Optional[str], zero: bool = False) -> float:
    """A number of levels from a tag.

    Args:
        text: Value of the tag.
        zero: Accept 0 (levels below ground).

    Returns:
        The number; NaN when missing or not a single number.
    """
    m = re.fullmatch(_NUMBER, (text or "").strip())
    value = float(m[1].replace(",", ".")) if m else np.nan
    return value if value > 0 or (zero and value == 0) else np.nan


def parse_year(text: Optional[str]) -> float:
    """Year of a ``start_date`` tag written as ``1925``, ``1925-04`` or ``1925-04-01``.

    Args:
        text: Value of the tag.

    Returns:
        The year; NaN for approximate or other forms.
    """
    m = _DATE.match((text or "").strip())
    return float(m[1]) if m else np.nan


def to_unified(features: pl.DataFrame) -> gpd.GeoDataFrame:
    """OpenStreetMap features in the unified schema.

    Args:
        features: Table of :func:`pygeofeatures.osm.load_features` (``osm_type``, ``osm_id``, ``tags``, ``geometry``).

    Returns:
        One row per polygon with a ``building`` tag other than ``no``.
    """
    geometry = shapely.from_wkb(features["geometry"].to_numpy()) if len(features) else np.array([], dtype=object)
    tags = [json.loads(t) for t in features["tags"]]
    keep = [i for i, t in enumerate(tags) if t.get("building") not in (None, "no") and geometry[i].geom_type in ("Polygon", "MultiPolygon")]
    tags = [tags[i] for i in keep]
    kinds, ids = features["osm_type"].to_list(), features["osm_id"].to_list()
    use = [t.get("building:use") or t["building"] for t in tags]
    b = gpd.GeoDataFrame({
        "building_id": [f"{kinds[i]}/{ids[i]}" for i in keep],
        "height_m": np.array([parse_height(t.get("height")) for t in tags], float),
        "floors_above": np.array([parse_count(t.get("building:levels")) for t in tags], float),
        "floors_below": np.array([parse_count(t.get("building:levels:underground"), zero=True) for t in tags], float),
        "year_built": np.array([parse_year(t.get("start_date")) for t in tags], float),
        "use_original": np.array(use, dtype=object),
        "use_class": np.array([USE_MAP.get(u, "unknown") for u in use], dtype=object),
    }, geometry=[geometry[i] for i in keep], crs=4326)
    b["footprint_m2"] = true_area_m2(b.geometry)
    return standardize(b, "osm", "*")


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None) -> gpd.GeoDataFrame:
    """OpenStreetMap buildings that touch ``aoi``, from the source :func:`pygeofeatures.osm.choose_source` picks.

    Args:
        aoi: Area of interest.
        cache_dir: Not used (extracts and answers stay in the ``osm`` cache folder).

    Returns:
        The buildings in the unified schema.
    """
    return to_unified(load_features({"building": "*"}, aoi, elements=("way", "relation")))


__all__ = ["load", "to_unified", "parse_height", "parse_count", "parse_year"]
