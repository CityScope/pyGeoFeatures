"""Your own geological map, cut to an area. Values are not changed."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Optional, Union

import geopandas as gpd
import shapely

from ...cache import default_cache_dir
from ...clients.raster import area_key, bounds_of, clip


def read(path: Union[str, Path], aoi: Any = None, mapping: Optional[Mapping[str, str]] = None, layer: Optional[str] = None,
         source: str = "local") -> gpd.GeoDataFrame:
    """A vector geological map in EPSG:4326.

    Args:
        path: Vector file.
        aoi: Cut the polygons to the box of this area.
        mapping: ``{new name: column of the file}``.
        layer: Layer of a file with several.
        source: Value of the column ``source`` when the file has none.

    Returns:
        The table with ``source`` and the columns of the file, renamed by ``mapping``.

    Raises:
        ValueError: The file has no coordinate system.
    """
    table = gpd.read_file(path, layer=layer)
    if table.crs is None:
        raise ValueError(f"{path} has no coordinate system")
    table = table.to_crs(4326).rename(columns={old: new for new, old in (mapping or {}).items()})
    if "source" not in table:
        table.insert(0, "source", source)
    if aoi is not None:
        table = gpd.clip(table, shapely.box(*bounds_of(aoi))).reset_index(drop=True)
    return table


def read_raster(path: Union[str, Path], aoi: Any, cache_dir: Optional[Union[str, Path]] = None) -> Path:
    """The window of a geological raster over an area, in its own grid.

    Args:
        path: Raster file.
        aoi: Area of interest.
        cache_dir: Cache folder; ``None`` = the package's cache.

    Returns:
        GeoTIFF with the nodata value of the file.
    """
    box = bounds_of(aoi)
    name = f"{Path(path).stem}_{area_key(box)}.tif"
    return clip([path], box, Path(cache_dir or default_cache_dir()) / "geology" / "user_units" / name, source=Path(path).stem)
