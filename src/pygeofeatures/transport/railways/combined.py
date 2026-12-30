"""Railway tracks of several sources, best first: Overture, OpenStreetMap."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import polars as pl
import shapely

from ... import overture
from ...osm import as_area, download_geofabrik
from .worldwide.osm.loader import SCHEMA, load_railways as load_osm
from .worldwide.overture import load_railways as load_overture


def _frame(table: pl.DataFrame) -> gpd.GeoDataFrame:
    """Tracks as a GeoDataFrame."""
    data = table.drop("geometry").to_pandas()
    return gpd.GeoDataFrame(data, geometry=shapely.from_wkb(table["geometry"].to_numpy()), crs=4326)


def load_tracks(aoi: Any, sources: overture.order.Sources = None, buffer_m: float = 20.0, cache_dir: Optional[str] = None,
                pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Rail, metro and tram tracks from several sources.

    Args:
        aoi: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Buffer around the better lines, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None = the smallest Geofabrik extract.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them.

    Returns:
        The columns of ``load_railways``, ``source`` and lines (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    builtin = {"overture": lambda: _frame(load_overture(aoi, cache_dir=cache_dir, release=release)),
               "osm": lambda: _frame(load_osm(pbf or download_geofabrik(as_area(aoi), cache_dir), as_area(aoi)))}
    return overture.merged(overture.resolve(sources, builtin, own, aoi), buffer_m, "length", [c for c in SCHEMA if c != "geometry"])
