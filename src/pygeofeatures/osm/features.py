"""Features of an area by tag (points, lines, areas) and the administrative area of a point.

    from pygeofeatures.osm import load_features
    schools = load_features({"amenity": "school"}, aoi)                                  # the source is chosen, what is read is kept
    parks = load_features([{"leisure": ["park", "garden"]}, {"landuse": "forest"}], aoi, pbf)   # any of several; or a file on disk

What was read from an extract is kept as a parquet file beside it (folder ``features``).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import geopandas as gpd
import numpy as np
import polars as pl
import shapely

from .areas import as_area, bounds
from .extracts import download_geofabrik
from .overpass import overpass_features
from .reader import ELEMENTS, Tags, read_features
from .source import OVERPASS_MAX_KM2, choose_source

def load_features(tags: Tags, area: Any = None, pbf: Union[str, Path, None] = None, elements: Iterable[str] = ELEMENTS, clip: bool = True, output_folder: Optional[str] = None, keep: bool = True,
                  overpass_max_km2: float = OVERPASS_MAX_KM2) -> pl.DataFrame:
    """The features with some tags in an area.

    Args:
        tags: ``{key: value}``, ``{key: [values]}`` or ``{key: "*"}`` for any value; all the tags of a mapping must be there. A list of mappings asks for any of them.
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``; None = the whole file (``pbf`` is needed then).
        pbf: The ``.osm.pbf`` file; None chooses the source (`choose_source`).
        elements: Which of ``node``, ``way`` and ``relation`` to read.
        clip: Only the features that touch the area itself, not just its bounding box.
        output_folder: Where a downloaded extract goes; None = the ``osm`` folder of the shared cache.
        keep: Keep what was read beside the extract and use it the next time.
        overpass_max_km2: Without an extract on disk, smaller areas are asked to Overpass; 0 never asks.

    Returns:
        ``osm_type``, ``osm_id``, ``tags`` (JSON) and ``geometry`` (WKB, EPSG:4326). Closed ways and relations with closed outer ways are areas.
    """
    if pbf is None and area is None:
        raise ValueError("give an area or a pbf")
    box, elements = bounds(area), tuple(elements)
    groups = [dict(t) for t in ([tags] if isinstance(tags, Mapping) else tags)]
    if pbf is None:
        source = choose_source(area, output_folder, overpass_max_km2)
        if source.kind == "download":
            pbf = download_geofabrik(as_area(area), output_folder)
        else:
            pbf = source.path
    if pbf is None:
        out = overpass_features(groups, box, elements, output_folder, keep)
    else:
        out = _extract_features(Path(pbf), groups, box, elements, keep)
    if clip and box is not None and len(out) and not isinstance(area, (tuple, list, np.ndarray)):
        shape = as_area(area).union_all()
        shapely.prepare(shape)
        out = out.filter(pl.Series(shapely.intersects(shape, shapely.from_wkb(out["geometry"].to_numpy()))))
    return out

def _extract_features(pbf: Path, groups: list, box: Optional[tuple], elements: tuple, keep: bool) -> pl.DataFrame:
    """`read_features` of a file, kept beside it."""
    stat = pbf.stat()
    key = json.dumps([pbf.name, stat.st_size, int(stat.st_mtime), groups, box and [round(v, 6) for v in box], elements], sort_keys=True, default=list)
    file = pbf.parent / "features" / f"{hashlib.sha1(key.encode()).hexdigest()[:20]}.parquet"
    if keep and file.is_file():
        return pl.read_parquet(file)
    out = read_features(str(pbf), groups, elements, box)
    if keep:
        try:
            file.parent.mkdir(exist_ok=True)
            part = file.with_suffix(f".{os.getpid()}.part")
            out.write_parquet(part)
            part.replace(file)
        except OSError:      # a folder that cannot be written to
            pass
    return out

def tag_columns(features: pl.DataFrame) -> pl.DataFrame:
    """`load_features` with a column per tag in place of ``tags`` (a tag called as one of the other columns gets the prefix ``tag_``)."""
    tags = [json.loads(t) for t in features["tags"]]
    names = sorted({k for t in tags for k in t})
    other = features.drop("tags")
    return other.with_columns([pl.Series(f"tag_{k}" if k in other.columns else k, [t.get(k) for t in tags], dtype=pl.Utf8) for k in names])


def admin_boundary(lat: float, lon: float, name: Optional[str] = None, admin_levels: Sequence[int] = (8, 7, 9), pbf: Union[str, Path, None] = None, output_folder: Optional[str] = None) -> Optional[gpd.GeoDataFrame]:
    """The administrative area that holds a point.

    Args:
        lat: Latitude of the point.
        lon: Longitude of the point.
        name: Only an area with this name (capitals do not count).
        admin_levels: Values of ``admin_level``, the preferred one first (https://wiki.openstreetmap.org/wiki/Tag:boundary%3Dadministrative).
        pbf: See `load_features`.
        output_folder: See `load_features`.

    Returns:
        One row with ``name``, ``admin_level``, ``osm_id`` and the geometry, None when there is no such area.
    """
    d = 1e-4
    found = load_features({"boundary": "administrative", "admin_level": [str(a) for a in admin_levels]}, (lon - d, lat - d, lon + d, lat + d), pbf, elements=("relation",), output_folder=output_folder)
    rows = []
    for i, tags, g in found.select("osm_id", "tags", "geometry").iter_rows():
        t, g = json.loads(tags), shapely.from_wkb(g)
        if g.geom_type in ("Polygon", "MultiPolygon") and g.covers(shapely.Point(lon, lat)) and (name is None or t.get("name", "").strip().lower() == name.strip().lower()):
            rows.append((list(map(int, admin_levels)).index(int(t["admin_level"])), g.area, t.get("name"), int(t["admin_level"]), i, g))
    if not rows:
        return None
    best = min(rows, key=lambda r: r[:2])
    return gpd.GeoDataFrame({"name": [best[2]], "admin_level": [best[3]], "osm_id": [best[4]]}, geometry=[best[5]], crs=4326)
