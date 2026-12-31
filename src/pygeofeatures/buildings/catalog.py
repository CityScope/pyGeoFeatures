"""The building sources with a loader, as their ``schema.json`` describes them, and ids for a table that mixes sources."""
from __future__ import annotations

import hashlib
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from pygeofeatures.buildings import BY_COUNTRY, NO_FOOTPRINT, SOURCES, source_schema

_WORLDWIDE = ("overture", "osm", "gba", "microsoft")


def list_sources() -> pd.DataFrame:
    """The sources that can be loaded.

    Returns:
        One row per source: ``source``, ``name``, ``license``, ``url``, ``citation`` (each null when its ``schema.json`` does not say it),
        ``countries`` (ISO3 codes that select it; empty for worldwide ones), ``footprints`` (``False`` for points) and ``default`` (read by
        the priority functions when ``sources`` is not given, for an area it covers).
    """
    here = Path(__file__).resolve().parent
    rows = []
    for source, module in SOURCES.items():
        if not (here / module.replace(".", "/") / "loader.py").is_file():
            continue
        schema = source_schema(source)
        countries = [c for c, names in BY_COUNTRY.items() if source in names and source not in _WORLDWIDE]
        footprints = source not in NO_FOOTPRINT
        rows.append({"source": source, **{k: schema.get(k) for k in ("name", "license", "url", "citation")}, "countries": countries,
                     "footprints": footprints, "default": footprints and (source in _WORLDWIDE or bool(countries))})
    return pd.DataFrame(rows)


def unique_ids(buildings: gpd.GeoDataFrame) -> pd.Series:
    """One id per building, ``<source>/<building_id>``.

    The ids of the sources are kept, so a building has the same id while its source keeps it. Rows that would share one get ``_2``, ``_3`` ...
    in the order of their geometries, not of the rows.

    Args:
        buildings: Table with ``source``, ``building_id`` and geometry. A row without ``building_id`` gets one from its geometry.

    Returns:
        Unique strings, indexed like ``buildings``.
    """
    shapes = pd.Series(shapely.to_wkb(shapely.normalize(buildings.geometry.to_numpy()), hex=True), dtype=object)
    ids = []
    for source, given, shape in zip(buildings["source"], buildings["building_id"], shapes):
        missing = pd.isna(given) or str(given).strip() == ""
        ids.append(f"{source}/{hashlib.sha1(shape.encode()).hexdigest()[:12] if missing else given}")
    taken, out = set(ids), [None] * len(ids)
    seen: set = set()
    for i in shapes.sort_values(kind="stable").index:
        new, n = ids[i], 1
        while new in seen or (n > 1 and new in taken):
            n += 1
            new = f"{ids[i]}_{n}"
        seen.add(new)
        out[i] = new
    return pd.Series(out, index=buildings.index, dtype=object)


__all__ = ["list_sources", "unique_ids"]
