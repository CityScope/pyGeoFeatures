"""Layers of your own footprints in the unified schema, to be combined with the sources of :mod:`pygeofeatures.buildings.combined`."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from pygeofeatures.buildings import COLUMNS, standardize, true_area_m2

Layer = Union[gpd.GeoDataFrame, str, Path]


_NUMERIC = ("footprint_m2", "floors_above", "floors_below", "height_m", "built_area_m2", "dwellings", "units", "population_night",
            "population_day", "year_built")


@dataclass(frozen=True)
class OwnLayer:
    """A layer of yours that needs its columns mapped. The fields are the arguments of :func:`own_layer`."""

    data: Layer
    columns: Optional[Mapping[str, str]] = None
    id_column: Optional[str] = None
    keep_columns: bool = False


def _renamed(table: gpd.GeoDataFrame, name: str, columns: Mapping[str, str], id_column: Optional[str]) -> gpd.GeoDataFrame:
    """The table with your columns under the names of the schema; a mapped column replaces one that had that name."""
    wanted = {**columns, **({id_column: "building_id"} if id_column else {})}
    missing = [c for c in wanted if c not in table.columns]
    if missing:
        raise ValueError(f"the layer {name!r} has no columns {missing}")
    unknown = [c for c in wanted.values() if c not in COLUMNS]
    if unknown:
        raise ValueError(f"not columns of the schema: {unknown}; known: {COLUMNS}")
    if len(set(wanted.values())) < len(wanted):
        raise ValueError(f"two columns of the layer {name!r} are mapped to one: {wanted}")
    replaced = [new for old, new in wanted.items() if new != old and new in table.columns and new not in wanted]
    return table.drop(columns=replaced).rename(columns=wanted)


def own_layer(data: Layer, name: str, aoi: Optional[gpd.GeoDataFrame] = None, country: Optional[str] = None, *,
              columns: Optional[Mapping[str, str]] = None, id_column: Optional[str] = None, keep_columns: bool = False) -> gpd.GeoDataFrame:
    """Your footprints in the unified schema.

    Columns named as those of the schema are read (``building_id``, ``height_m``, ``floors_above``, ``year_built`` ...), after the mapping of
    ``columns``. What the layer does not say stays null; a number that cannot be read is null. ``footprint_m2`` is measured from the polygon
    when missing.

    Args:
        data: GeoDataFrame or file (GeoParquet, or any file GeoPandas reads), with a coordinate system.
        name: Value of ``source``.
        aoi: Keep the footprints with a point inside this area; ``None`` = all.
        country: ISO3 code written when the layer has no ``country``.
        columns: ``{your column: schema column}``.
        id_column: Your column with the building id.
        keep_columns: Also return your other columns, after those of the schema.

    Returns:
        The footprints (EPSG:4326). Rows without a ``building_id`` get ``<name>/<row>``.

    Raises:
        ValueError: The layer has no coordinate system, or a mapping names a column that does not exist.
    """
    if isinstance(data, gpd.GeoDataFrame):
        table = data
    else:
        table = gpd.read_parquet(data) if Path(data).suffix in (".parquet", ".geoparquet") else gpd.read_file(data)
    if table.crs is None:
        raise ValueError(f"the layer {name!r} has no coordinate system")
    table = _renamed(table.to_crs(4326), name, columns or {}, id_column)
    for column in (c for c in _NUMERIC if c in table):
        table[column] = pd.to_numeric(table[column], errors="coerce")
    table = table[table.geometry.notna() & ~table.geometry.is_empty].reset_index(drop=True)
    table["geometry"] = table.geometry.make_valid()
    if aoi is not None and len(table):
        shape = aoi.to_crs(4326).geometry.make_valid().union_all()
        points = table.geometry.representative_point()
        table = table[shapely.contains_xy(shape, points.x.to_numpy(), points.y.to_numpy())].reset_index(drop=True)
    given = table["building_id"] if "building_id" in table else [None] * len(table)
    table["building_id"] = [f"{name}/{i}" if v is None or v != v or str(v).strip() == "" else str(v) for i, v in enumerate(given)]
    if len(table):
        area = true_area_m2(table.geometry)
        table["footprint_m2"] = table["footprint_m2"].fillna(dict(enumerate(area))) if "footprint_m2" in table else area
    if "built_area_m2" in table:   # a floor area you give is kept when heights are completed
        method = table["built_area_method"].astype(object) if "built_area_method" in table else pd.Series(None, index=table.index, dtype=object)
        table["built_area_method"] = method.mask(table["built_area_m2"].notna() & method.isna(), "reported_floor_area")
    nation = table["country"] if "country" in table else country
    out = standardize(table[[c for c in table.columns if c in COLUMNS or c == table.geometry.name]], name, country)
    out["country"] = np.asarray(nation, dtype=object) if "country" in table else nation
    if keep_columns:
        for column in (c for c in table.columns if c not in COLUMNS and c != table.geometry.name and c != "geometry"):
            out[column] = table[column].to_numpy()
    return out


__all__ = ["OwnLayer", "own_layer"]
