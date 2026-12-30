"""Fault sources joined in an order of priority (``pygeofeatures.priority``, rule ``"length"``)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

import geopandas as gpd

from ...overture.order import Own, resolve
from ...priority import combine
from .table import SCHEMA, TRIPLES
from .worldwide.gem import load as load_gem

#: built-in sources, best first: ``load(aoi, cache_dir)``
SOURCES = {"gem": load_gem}
#: default distance within which a trace of a worse source is the same fault
BUFFER_M = 1000.0


def load_faults(aoi: Any, sources: Optional[Union[Sequence[str], Mapping[str, Optional[gpd.GeoDataFrame]]]] = None,
                buffer_m: float = BUFFER_M, cache_dir: Optional[Union[str, Path]] = None, min_outside: float = 0.5,
                skip_errors: bool = False, own: Own = None) -> gpd.GeoDataFrame:
    """Active fault traces of an area from one or several sources, best first.

    Args:
        aoi: Area of interest.
        sources: Names of :data:`SOURCES`, or ``{name: table}`` where ``None`` stands for the built-in source of
            that name. ``None`` = all built-in sources.
        buffer_m: A trace of a worse source is added when at least ``min_outside`` of its length is farther than
            this from the better traces, in metres.
        cache_dir: Cache folder; ``None`` = the package's cache.
        min_outside: Share of the length outside the buffer.
        skip_errors: Go on without a source that fails.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them.

    Returns:
        EPSG:4326 lines with ``source``, the columns of ``schema.json`` and the published columns.

    Raises:
        ValueError: Unknown source name.
    """
    loaders = resolve(sources or None, {name: (lambda n=name: SOURCES[n](aoi, cache_dir)) for name in SOURCES}, own, aoi)
    out = combine(loaders, buffer_m, rule="length", min_outside=min_outside, skip_errors=skip_errors)
    if not len(out):
        columns = ["source", *SCHEMA, *(f"{n}{s}" for n in TRIPLES for s in ("_min", "_max"))]
        empty = gpd.GeoDataFrame(columns=columns, geometry=[], crs=4326)
        empty.attrs.update(out.attrs)
        return empty
    return out
