"""The sources of a combined function, best first, and their union by :func:`pygeofeatures.priority.combine`."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Union

import geopandas as gpd

from pygeofeatures.osm.areas import as_area, bounds
from pygeofeatures.priority import Source, combine

#: peninsula with the Balearics, Ceuta and Melilla, and the Canary Islands (west, south, east, north)
_SPAIN = ((-9.4, 35.1, 4.4, 43.9), (-18.3, 27.5, -13.3, 29.5))
Sources = Union[None, Sequence[str], Mapping[str, Optional[Source]]]
Own = Optional[Mapping[str, Union[gpd.GeoDataFrame, str, Path]]]


def in_spain(aoi: Any) -> bool:
    """Whether the box of an area meets the boxes around Spain.

    Args:
        aoi: Any form of an area.

    Returns:
        True where the official sources of Spain are asked.
    """
    w, s, e, n = bounds(aoi)
    return any(w <= x1 and e >= x0 and s <= y1 and n >= y0 for x0, y0, x1, y1 in _SPAIN)


def _own_table(data: Union[gpd.GeoDataFrame, str, Path], name: str, aoi: Any, needs: Sequence[str]) -> gpd.GeoDataFrame:
    """A table of yours in EPSG:4326, with the elements that touch the area."""
    if isinstance(data, gpd.GeoDataFrame):
        table = data
    else:
        table = gpd.read_parquet(data) if Path(data).suffix in (".parquet", ".geoparquet") else gpd.read_file(data)
    if table.crs is None:
        raise ValueError(f"the source {name!r} has no coordinate system")
    missing = [c for c in needs if c not in table]
    if missing:
        raise ValueError(f"the source {name!r} needs the columns {missing}")
    table = table.to_crs(4326).rename_geometry("geometry") if table.geometry.name != "geometry" else table.to_crs(4326)
    return table if aoi is None else table[table.intersects(as_area(aoi).union_all())].reset_index(drop=True)


def resolve(sources: Sources, builtin: Mapping[str, Callable[[], gpd.GeoDataFrame]], own: Own = None, aoi: Any = None,
            needs: Sequence[str] = ()) -> Dict[str, Source]:
    """The sources asked for, in order.

    Args:
        sources: ``None`` = every built-in one in its order; names of built-in ones in the wanted order; or ``{name: table}`` in order, where
            a table can be a function without arguments and ``None`` means the built-in source of that name.
        builtin: ``{name: function}`` in the default order.
        own: ``{name: table or file}`` of your sources. They go first, except those named in ``sources``, which keep that place.
        aoi: Any form of an area; elements of ``own`` outside it are left out.
        needs: Columns that a table of ``own`` must have.

    Returns:
        ``{name: table or function}``.

    Raises:
        ValueError: A name without a table is not built in, a name of ``own`` is, or a table of ``own`` lacks a column or a coordinate system.
    """
    taken = [n for n in own or {} if n in builtin]
    if taken:
        raise ValueError(f"names already used by built-in sources: {taken}")
    mine = {n: _own_table(data, n, aoi, needs) for n, data in (own or {}).items()}
    builtin = {**builtin, **mine}
    if sources is None:
        return {**mine, **builtin}
    given = sources if isinstance(sources, Mapping) else {name: None for name in ([sources] if isinstance(sources, str) else sources)}
    unknown = [n for n, v in given.items() if v is None and n not in builtin]
    if unknown:
        raise ValueError(f"unknown sources {unknown}; built in: {list(builtin)}")
    chosen = {n: builtin[n] if v is None else v for n, v in given.items()}
    return {**{n: t for n, t in mine.items() if n not in chosen}, **chosen}


def merged(sources: Mapping[str, Source], buffer_m: float, rule: str, columns: Sequence[str], category: Optional[str] = None) -> gpd.GeoDataFrame:
    """:func:`pygeofeatures.priority.combine` with a stable set of columns.

    A ``source`` value of a table that starts with the name of its source (``osm:start_date``) is kept; any other is the name.

    Args:
        sources: ``{name: table or function}``, best first.
        buffer_m: Buffer around the better elements, in metres.
        rule: A rule of :mod:`pygeofeatures.priority`.
        columns: Columns the result always has besides ``source`` and the geometry.
        category: With ``"distance"``, column with the category.

    Returns:
        ``columns``, any further column of the tables, ``source`` and the geometry (EPSG:4326); ``attrs["sources"]`` as in ``combine``.
    """
    out = combine(sources, buffer_m, rule, category=category, source_column="_from")
    report = out.attrs["sources"]
    own = out["source"] if "source" in out else [None] * len(out)
    out["source"] = [v if isinstance(v, str) and v.startswith(n) else n for v, n in zip(own, out.pop("_from"))] if len(out) else []
    for c in columns:
        if c not in out:
            out[c] = None
    out.attrs["sources"] = report
    return out
