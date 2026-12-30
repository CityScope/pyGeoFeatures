"""Schools, kindergartens, colleges and universities of OpenStreetMap.

Levels come from ``isced:level`` (else from ``amenity``), ownership from ``operator:type``, students from ``students``.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import pandas as pd
import shapely

from ....osm import load_features, tag_columns
from ...columns import COLUMNS, typed

AMENITIES = ("kindergarten", "school", "college", "university")
_ISCED = {0: "early", 1: "primary", 2: "secondary", 3: "secondary", 4: "other_tertiary", 5: "other_tertiary", 6: "university", 7: "university", 8: "university"}
_AMENITY = {"kindergarten": "early", "college": "other_tertiary", "university": "university"}
_OWNERSHIP = {"public": "public", "government": "public", "private": "private", "private_non_profit": "private", "religious": "private", "ngo": "private"}


def load(area: Any, pbf: Union[str, Path, None] = None, cache_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """The education centres of an area.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        pbf: ``.osm.pbf`` file; None chooses the source (`pygeofeatures.osm.choose_source`).
        cache_dir: Folder of the extracts and answers; None = the ``osm`` cache.

    Returns:
        One row per feature (EPSG:4326) with the columns of the schema and ``osm_type``, ``osm_id``.
    """
    found = tag_columns(load_features({"amenity": list(AMENITIES)}, area, pbf, output_folder=cache_dir))
    rows = [_row(tags) for tags in found.drop("geometry").iter_rows(named=True)]
    table = typed(pd.DataFrame(rows, columns=["osm_type", "osm_id", *COLUMNS]))
    return gpd.GeoDataFrame(table, geometry=shapely.from_wkb(found["geometry"].to_numpy()), crs=4326)


def _row(tags: dict) -> dict:
    isced = {int(v) for v in re.findall(r"[0-8]", tags.get("isced:level") or "")}
    levels = {_ISCED[v] for v in isced} or {_AMENITY.get(tags["amenity"]) or (tags.get("school") if tags.get("school") in ("primary", "secondary") else None)} - {None}
    students = (tags.get("students") or "").strip()
    return {"osm_type": tags["osm_type"], "osm_id": tags["osm_id"], "name": tags.get("name"), "ownership": _OWNERSHIP.get(tags.get("operator:type")),
            **{f"level_{level}": (level in levels) if levels else None for level in ("early", "primary", "secondary", "university", "other_tertiary")},
            "students": int(students) if students.isdigit() else None, "source": "osm", "source_id": f"{tags['osm_type']}/{tags['osm_id']}"}
