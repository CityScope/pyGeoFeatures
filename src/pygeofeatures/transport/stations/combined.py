"""Stations and stops of several sources, best first: Overture, OpenStreetMap."""
from __future__ import annotations

from typing import Any, Iterable, Optional

import geopandas as gpd

from ... import overture
from ...osm import as_area, download_geofabrik
from .table import COLUMNS as STATION_COLUMNS
from .table import MODES
from .worldwide.osm import COLUMNS as STOP_COLUMNS
from .worldwide.osm import STOP_MODES, load_osm_stations, load_osm_stops
from .worldwide.overture import load_overture_stations, load_overture_stops


def load_stations(area: Any, sources: overture.order.Sources = None, buffer_m: float = 20.0, cache_dir: Optional[str] = None,
                  pbf: Optional[str] = None, release: Optional[str] = None, modes: Iterable[str] = MODES,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """The station table from several sources; a point is left out when a better one of the same mode is within the buffer.

    Args:
        area: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Distance, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None chooses the source.
        release: Overture release; None = the newest.
        modes: Any of ``rail``, ``metro``, ``tram``, ``bus``.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them. They need the column ``mode``.

    Returns:
        The columns of ``load_osm_stations``. Only OpenStreetMap has dates. ``attrs["sources"]`` holds what each source gave.
    """
    modes = tuple(modes)
    builtin = {"overture": lambda: load_overture_stations(area, modes, cache_dir, release), "osm": lambda: load_osm_stations(area, modes, pbf, cache_dir)}
    return overture.merged(overture.resolve(sources, builtin, own, area, ("mode",)), buffer_m, "distance", [c for c in STATION_COLUMNS if c != "source"], "mode")


def load_stops(area: Any, sources: overture.order.Sources = None, buffer_m: float = 20.0, cache_dir: Optional[str] = None,
               pbf: Optional[str] = None, release: Optional[str] = None, modes: Iterable[str] = STOP_MODES,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Every station and stop from several sources, with the columns of ``load_osm_stops``.

    Args:
        area: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Distance, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None = the smallest Geofabrik extract.
        release: Overture release; None = the newest.
        modes: Modes to keep (``STOP_MODES``).
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them. They need the column ``mode``.

    Returns:
        The columns of ``load_osm_stops``, ``source`` and points (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    modes = tuple(modes)
    builtin = {"overture": lambda: load_overture_stops(area, modes, cache_dir, release),
               "osm": lambda: load_osm_stops(pbf or download_geofabrik(as_area(area), cache_dir), as_area(area), modes)}
    return overture.merged(overture.resolve(sources, builtin, own, area, ("mode",)), buffer_m, "distance", STOP_COLUMNS, "mode")
