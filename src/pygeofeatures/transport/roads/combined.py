"""Roads of several sources, best first: Overture, OpenStreetMap."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd

from ... import overture
from .worldwide.osm import COLUMNS, load_osm_roads
from .worldwide.overture import load_overture_roads


def load_roads(area: Any, sources: overture.order.Sources = None, buffer_m: float = 20.0, cache_dir: Optional[str] = None,
               pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Roads from several sources. Only OpenStreetMap has dates.

    Args:
        area: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Buffer around the better lines, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None chooses the source.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them.

    Returns:
        The columns of ``load_osm_roads`` and lines (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    builtin = {"overture": lambda: load_overture_roads(area, cache_dir, release), "osm": lambda: load_osm_roads(area, pbf, cache_dir)}
    return overture.merged(overture.resolve(sources, builtin, own, area), buffer_m, "length", [c for c in COLUMNS if c != "source"])
