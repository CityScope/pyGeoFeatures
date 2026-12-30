"""GlobalBuildingAtlas footprints of a small area, without downloading whole tiles.

Reads the copy of the LoD1 dataset in GeoParquet on Source Cooperative. DuckDB fetches only the row groups that touch the area.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from pygeofeatures.buildings.worldwide.gba.footprints import _gba_dir, _true_area_m2, tiles_for_bbox

URL = "https://data.source.coop/tge-labs/globalbuildingatlas-lod1/{tile}.parquet"
COLUMNS = ("source", "id", "region", "height", "height_var", "footprint_m2")


def _read_tile(con, url: str, box: tuple) -> gpd.GeoDataFrame:
    """Buildings of one tile that intersect a box."""
    query = f"""SELECT source, id, region, height, var AS height_var, ST_AsWKB(geometry) AS wkb FROM read_parquet('{url}')
                WHERE ST_Intersects(geometry, ST_MakeEnvelope({box[0]}, {box[1]}, {box[2]}, {box[3]}))"""
    table = con.sql(query).df()
    geometry = shapely.from_wkb([bytes(g) for g in table.pop("wkb")])
    return gpd.GeoDataFrame(table, geometry=geometry, crs=4326)


def read_area(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None, refresh: bool = False) -> gpd.GeoDataFrame:
    """GBA footprints that touch an area, with their LoD1 height.

    Args:
        aoi: Area of interest.
        cache_dir: Cache folder; ``None`` = the package's cache.
        refresh: Ignore the cached file.

    Returns:
        The columns of ``load_buildings`` (EPSG:4326). A height that GBA does not have is null.
    """
    import duckdb

    shape = aoi.to_crs(4326).union_all()
    box = tuple(float(v) for v in shape.bounds)
    key = hashlib.sha1(shape.wkb).hexdigest()[:12]
    cache = _gba_dir(cache_dir) / "_aoi" / f"area_{key}.parquet"
    if cache.is_file() and not refresh:
        return gpd.read_parquet(cache)
    parts = []
    with duckdb.connect() as con:
        con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial")
        for tile in tiles_for_bbox(*box):
            try:
                parts.append(_read_tile(con, URL.format(tile=tile), box))
            except duckdb.HTTPException as exc:
                if "404" not in str(exc):   # 404: no buildings in the tile (sea)
                    raise
    parts = [p for p in parts if len(p)]
    if parts:
        out = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326).drop_duplicates(subset=["source", "id", "region"])
        out = out[shapely.intersects(out.geometry.to_numpy(), shape)].reset_index(drop=True)
        out["height"] = out["height"].where(out["height"] > 0)
        out["footprint_m2"] = _true_area_m2(out.geometry.to_crs(3857))
        out = out[[*COLUMNS, "geometry"]]
    else:
        out = gpd.GeoDataFrame({c: np.array([], dtype=object if c in COLUMNS[:3] else float) for c in COLUMNS}, geometry=[], crs=4326)
    cache.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(cache)
    return out
