"""The Overture types, the columns read by default and the flattening of nested fields (https://docs.overturemaps.org/schema/)."""
from __future__ import annotations

import re
from typing import Any, Optional, Tuple

import geopandas as gpd
import pandas as pd

from pygeofeatures.clients.overture import first_source

COLUMNS = {
    "address": ("country", "postcode", "street", "number", "unit", "postal_city", "sources"),
    "bathymetry": ("depth", "sources"),
    "building": ("names", "subtype", "class", "height", "min_height", "num_floors", "num_floors_underground", "is_underground", "has_parts", "roof_shape", "roof_material",
                 "facade_material", "sources"),
    "building_part": ("names", "building_id", "height", "min_height", "num_floors", "sources"),
    "connector": ("sources",),
    "division": ("names", "subtype", "class", "country", "region", "admin_level", "population", "wikidata", "parent_division_id", "sources"),
    "division_area": ("names", "subtype", "class", "country", "region", "admin_level", "division_id", "is_land", "sources"),
    "division_boundary": ("subtype", "class", "country", "region", "admin_level", "division_ids", "is_disputed", "sources"),
    "infrastructure": ("names", "subtype", "class", "height", "surface", "source_tags", "sources"),
    "land": ("names", "subtype", "class", "elevation", "surface", "source_tags", "sources"),
    "land_cover": ("subtype", "sources"),
    "land_use": ("names", "subtype", "class", "surface", "source_tags", "sources"),
    "place": ("names", "basic_category", "taxonomy", "confidence", "operating_status", "brand", "addresses", "sources"),
    "segment": ("names", "subtype", "class", "subclass", "connectors", "road_flags", "rail_flags", "road_surface", "speed_limits", "access_restrictions", "sources"),
    "water": ("names", "subtype", "class", "is_salt", "is_intermittent", "source_tags", "sources"),
}
KINDS = tuple(COLUMNS)
_RECORD = re.compile(r"^([nwr])(\d+)")
_ELEMENTS = {"n": "node", "w": "way", "r": "relation"}


def osm_element(record_id: Any) -> Tuple[Optional[str], Optional[int]]:
    """OpenStreetMap element of a record id such as ``w420902098@19``.

    Args:
        record_id: ``record_id`` of a source.

    Returns:
        ``(osm_type, osm_id)``; ``(None, None)`` for a record of another dataset.
    """
    found = _RECORD.match(record_id) if isinstance(record_id, str) else None
    return (_ELEMENTS[found[1]], int(found[2])) if found else (None, None)


def _primary(value: Any) -> Optional[str]:
    """``primary`` of a struct, ``None`` when there is none."""
    return value.get("primary") if isinstance(value, dict) else None


def _first(value: Any, key: str) -> Optional[str]:
    """``key`` of the first struct of a list."""
    return value[0].get(key) if value is not None and len(value) else None


def flatten(table: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Nested fields as plain columns.

    ``names`` gives ``name``; ``sources`` gives ``source_dataset`` and ``record_id``; ``brand`` gives ``brand``; ``addresses`` gives ``address``;
    ``basic_category`` and ``taxonomy`` give ``category`` and ``category_primary``; ``source_tags`` becomes a ``dict``. Other columns are kept.
    A missing text is ``None``.

    Args:
        table: Rows of one type.

    Returns:
        A new table.
    """
    out = table.copy()
    for c in out.columns.drop(out.geometry.name):
        if isinstance(out[c].dtype, pd.StringDtype):
            out[c] = pd.Series([v if isinstance(v, str) else None for v in out[c]], index=out.index, dtype=object)
    def column(values) -> pd.Series:
        return pd.Series(list(values), index=out.index, dtype=object)

    if "names" in out:
        out["name"] = column(_primary(v) for v in out.pop("names"))
    if "sources" in out:
        sources = out.pop("sources")
        out["source_dataset"] = column(first_source(v) for v in sources)
        out["record_id"] = column(_first(v, "record_id") for v in sources)
    if "brand" in out:
        out["brand"] = column(_primary(v.get("names")) if isinstance(v, dict) else None for v in out["brand"])
    if "addresses" in out:
        out["address"] = column(_first(v, "freeform") for v in out.pop("addresses"))
    if "basic_category" in out:
        out = out.rename(columns={"basic_category": "category"})
    if "taxonomy" in out:
        out["category_primary"] = column(_primary(v) for v in out.pop("taxonomy"))
    if "source_tags" in out:
        out["source_tags"] = column(dict(v) if v is not None and not isinstance(v, float) else {} for v in out["source_tags"])
    return out
