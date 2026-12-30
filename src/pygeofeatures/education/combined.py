"""Schools and universities of several sources, best first: the official list of the country, Overture, OpenStreetMap."""
from __future__ import annotations

from typing import Any, Optional

import geopandas as gpd
import numpy as np
import pandas as pd

from .. import overture
from .columns import COLUMNS, typed
from .regions.spain.rcd import load as load_spain
from .worldwide.osm import load as load_osm
from .worldwide.overture import load as load_overture


def _with_stage(table: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """The table with ``_stage``: ``early``, ``tertiary`` or ``school`` (also when no level is stated)."""
    unknown = pd.Series(False, index=table.index)
    has = {level: table.get(f"level_{level}", unknown).fillna(False).to_numpy(bool) for level in ("early", "primary", "secondary", "university", "other_tertiary")}
    school = has["primary"] | has["secondary"]
    stage = np.where(~school & (has["university"] | has["other_tertiary"]), "tertiary", np.where(~school & has["early"], "early", "school"))
    return table.assign(_stage=stage.astype(object))


def load_schools(area: Any, sources: overture.order.Sources = None, buffer_m: float = 20.0, cache_dir: Optional[str] = None,
                 pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Education centres from several sources.

    A centre is left out when a better one of the same stage (early, school, tertiary) is within the buffer.

    Args:
        area: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``es_rcd`` (areas in Spain), ``overture``, ``osm``.
        buffer_m: Distance, in metres.
        cache_dir: Folder of the downloads; None = the package caches.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None chooses the source.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them.

    Returns:
        The columns of the education schema and areas or points (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    builtin = {"overture": lambda: load_overture(area, cache_dir, release), "osm": lambda: load_osm(area, pbf, cache_dir)}
    if overture.in_spain(area):
        builtin = {"es_rcd": lambda: load_spain(area, cache_dir=cache_dir), **builtin}
    chosen = overture.resolve(sources, builtin, own, area)
    staged = {name: (lambda v=value: _with_stage(v() if callable(v) else v)) for name, value in chosen.items()}
    out = overture.merged(staged, buffer_m, "distance", ["osm_type", "osm_id", *(c for c in COLUMNS if c != "source")], "_stage")
    report = out.attrs["sources"]
    out = typed(out.drop(columns="_stage", errors="ignore"))
    out.attrs["sources"] = report
    return out
