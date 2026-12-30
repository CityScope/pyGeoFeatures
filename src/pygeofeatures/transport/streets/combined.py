"""Streets of several sources, best first: Overture, OpenStreetMap."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd

from ... import overture
from .worldwide.osm.lines import load_lines as load_osm
from .worldwide.overture import load_lines as load_overture


def load_streets(aoi: Any, sources: overture.order.Sources = None, buffer_m: float = 20.0, cache_dir: Optional[str] = None,
                 pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Streets and paths from several sources.

    A line of a worse source is added when most of its length is outside the buffer of the better ones.

    Args:
        aoi: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Buffer around the better lines, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None chooses the source.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them.

    Returns:
        ``highway``, ``name``, ``source`` and lines (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    builtin = {"overture": lambda: load_overture(aoi, cache_dir, release), "osm": lambda: load_osm(aoi, pbf, cache_dir)}
    return overture.merged(overture.resolve(sources, builtin, own, aoi), buffer_m, "length", ["highway", "name"])
