"""Land use of several sources, best first: official protected areas of the country, Overture, OpenStreetMap."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import geopandas as gpd
import pandas as pd

from .. import overture
from ..osm import as_area, download_geofabrik
from ..osm.areas import bounds
from .regions.spain import miteco
from .worldwide.osm.loader import SEA_TILE, coastline, load, sea
from .worldwide.overture import load as load_overture


def _osm(aoi: Any, pbf: Optional[str], cache_dir: Optional[str]) -> gpd.GeoDataFrame:
    """Areas and sea of the OpenStreetMap extract."""
    from shapely.geometry import box

    pbf = pbf or download_geofabrik(as_area(aoi), cache_dir)
    window = box(*bounds(aoi))
    coast = coastline(pbf)
    water = sea(coast[coast.intersects(window.buffer(SEA_TILE))])
    return pd.concat([load(pbf, bounds(aoi)), water[water.intersects(window)]], ignore_index=True)


def load_landuse(aoi: Any, sources: overture.order.Sources = None, buffer_m: float = 0.0, cache_dir: Optional[str] = None,
                 pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Land use from several sources.

    A worse source only fills what the better ones leave free. Protected areas are a status that lies over a use, so they are combined among
    themselves and never cut a use.

    Args:
        aoi: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``miteco`` (areas in Spain), ``overture``, ``osm``.
        buffer_m: Buffer around the better polygons, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None = the smallest Geofabrik extract.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them. They need the column ``kind``.

    Returns:
        ``kind``, ``source`` and polygons (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    builtin = {"overture": lambda: load_overture(aoi, cache_dir, release), "osm": lambda: _osm(aoi, pbf, cache_dir)}
    if overture.in_spain(aoi):
        folder = str(Path(cache_dir) / "miteco") if cache_dir else None
        builtin = {"miteco": lambda: miteco.load(as_area(aoi), data_dir=folder), **builtin}
    chosen = overture.resolve(sources, builtin, own, aoi, ("kind",))
    once = {name: lru_cache(maxsize=None)(value) if callable(value) else (lambda v=value: v) for name, value in chosen.items()}
    parts, report = [], {}
    for protected in (False, True):
        subset = {name: (lambda f=f, p=protected: f().loc[lambda t: (t["kind"] == "protected") == p, ["kind", "geometry"]]) for name, f in once.items()}
        part = overture.merged(subset, buffer_m, "clip", ["kind"])
        for name, row in part.attrs["sources"].items():
            total = report.setdefault(name, {"read": 0, "added": 0})
            total.update({k: v if k == "error" else total.get(k, 0) + v for k, v in row.items()})
        part.attrs = {}
        parts.append(part)
    out = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326)[["kind", "source", "geometry"]]
    out.attrs["sources"] = report
    return out
