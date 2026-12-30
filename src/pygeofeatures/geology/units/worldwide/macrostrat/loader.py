"""Vector tiles of the area, cut to each tile and joined by map unit."""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Sequence, Union

import geopandas as gpd
import mercantile
import pandas as pd
import pyogrio
import shapely

from .....cache import default_cache_dir
from .....clients.http import request
from .....clients.raster import bounds_of

URL = "https://tiles.macrostrat.org/carto/{z}/{x}/{y}.mvt"
MAX_TILES = 64
_MAX_ZOOM = 12


def _tiles(box: Sequence[float], zoom: int) -> List[mercantile.Tile]:
    """Tiles of a box at a zoom."""
    return list(mercantile.tiles(*box, zoom))


def _zooms(box: Sequence[float], zoom: Optional[int]) -> List[int]:
    """Zooms to try, finest first: the one asked, or every third zoom from the finest that fits the tile limit."""
    if zoom is not None:
        if len(_tiles(box, zoom)) > MAX_TILES:
            raise ValueError(f"zoom {zoom} needs more than {MAX_TILES} tiles: use a smaller zoom or area")
        return [zoom]
    finest = next(z for z in range(_MAX_ZOOM, -1, -1) if len(_tiles(box, z)) <= MAX_TILES)
    return list(range(finest, -1, -3))


def _read(tile: mercantile.Tile, folder: Path) -> Optional[gpd.GeoDataFrame]:
    """The units of one tile, cut to the tile, in EPSG:3857."""
    path = folder / str(tile.z) / str(tile.x) / f"{tile.y}.mvt"
    if not path.exists():
        content = request(URL.format(z=tile.z, x=tile.x, y=tile.y)).content
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_bytes(content)
        part.replace(path)
    if not path.stat().st_size or "units" not in [name for name, _ in pyogrio.list_layers(path)]:
        return None
    units = pyogrio.read_dataframe(path, layer="units")
    units.geometry = shapely.intersection(shapely.make_valid(units.geometry.to_numpy()), shapely.box(*mercantile.xy_bounds(tile)))
    return units


def load(aoi: Any, cache_dir: Optional[Union[str, Path]] = None, zoom: Optional[int] = None) -> gpd.GeoDataFrame:
    """Geological map units of the area.

    Args:
        aoi: Area of interest; the units are cut to its box.
        cache_dir: Cache folder; ``None`` = the package's cache.
        zoom: Tile zoom. A larger one gives more detailed maps and outlines. ``None`` = the finest up to 12 that
            needs at most :data:`MAX_TILES` tiles, then coarser ones while the service has no map there.

    Returns:
        EPSG:4326 polygons, one row per ``map_id``, with ``source`` and the published columns. ``ref_name`` and ``ref_year`` say which map each
        unit comes from, and ``ref_title`` often its scale. Empty where there is no map.

    Raises:
        ValueError: The zoom needs too many tiles.
    """
    box = bounds_of(aoi)
    folder = Path(cache_dir or default_cache_dir()) / "geology" / "macrostrat"
    parts: list = []
    for z in _zooms(box, zoom):
        parts = [t for t in (_read(tile, folder) for tile in _tiles(box, z)) if t is not None and len(t)]
        if parts:
            break
    if not parts:
        return gpd.GeoDataFrame(columns=["source", "map_id"], geometry=[], crs=4326)
    units = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=3857).drop(columns="mvt_id", errors="ignore")
    units = units[~units.geometry.is_empty].dissolve(by="map_id", as_index=False, aggfunc="first").to_crs(4326)
    units = gpd.clip(units, shapely.box(*box))
    units.insert(0, "source", "macrostrat")
    return units[units.geom_type.isin(["Polygon", "MultiPolygon"])].reset_index(drop=True)
