"""The table of features: ``osm_type``, ``osm_id``, ``tags`` (JSON) and ``geometry`` (WKB, EPSG:4326)."""
from __future__ import annotations

import json
from typing import Optional

import numpy as np
import polars as pl
import shapely

SCHEMA = {"osm_type": pl.Utf8, "osm_id": pl.Int64, "tags": pl.Utf8, "geometry": pl.Binary}


def features_table(geometry: dict, tags: dict, box: Optional[tuple]) -> pl.DataFrame:
    """The table of some elements.

    Args:
        geometry: ``{(osm_type, osm_id): shapely geometry}``.
        tags: ``{(osm_type, osm_id): {key: value}}``.
        box: Keep the geometries that touch this ``(west, south, east, north)``; None keeps all.

    Returns:
        The columns of ``SCHEMA``.
    """
    rows = [(k, i, json.dumps(tags[k, i], ensure_ascii=False), g) for (k, i), g in geometry.items()]
    shapes = np.array([r[3] for r in rows], dtype=object)
    if len(rows) and box is not None:
        keep = shapely.intersects(shapely.box(*shapely.bounds(shapes).T), shapely.box(*box))
        rows, shapes = [r for r, ok in zip(rows, keep) if ok], shapes[keep]
    return pl.DataFrame({"osm_type": [r[0] for r in rows], "osm_id": [r[1] for r in rows], "tags": [r[2] for r in rows], "geometry": shapely.to_wkb(shapes).tolist() if len(rows) else []}, schema=SCHEMA)
