"""Common fault columns (``schema.json``): published values under one set of names. Missing values stay null."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from ...clients.raster import bounds_of

SCHEMA = json.loads((Path(__file__).parent / "schema.json").read_text(encoding="utf-8"))
#: columns that come as a value with its minimum and maximum
TRIPLES = tuple(name for name, field in SCHEMA.items() if field.get("range"))
_NUMBER = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")
_CARDINALS = dict(zip("N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split(), np.arange(16) * 22.5))


def parse_triple(value: object) -> Tuple[float, float, float]:
    """Read a published ``"(best,min,max)"`` value.

    Args:
        value: Text such as ``"(1.5,0.5,2.5)"`` or ``"(38,,)"``, a number or nothing.

    Returns:
        ``(best, min, max)``, NaN for each missing part.
    """
    if value is None or value is pd.NA:
        return (np.nan,) * 3
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value), np.nan, np.nan
    parts = str(value).strip().strip("()[]").split(",")[:3]
    found = [_NUMBER.search(p) for p in parts]
    out = [float(m.group()) if m else np.nan for m in found]
    return tuple(out + [np.nan] * (3 - len(out)))  # type: ignore[return-value]


def direction_deg(value: object) -> float:
    """A dip direction in degrees clockwise from north.

    Args:
        value: Degrees or a compass label such as ``"NE"``.

    Returns:
        Degrees in [0, 360), NaN when there is none.
    """
    if value is None or value is pd.NA or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    text = str(value).strip().upper()
    if text in _CARDINALS:
        return float(_CARDINALS[text])
    match = _NUMBER.fullmatch(text)
    return float(match.group()) % 360.0 if match else np.nan


def slip_sense(value: object) -> Optional[str]:
    """A published slip type (English or Spanish) as a standard name.

    Args:
        value: Text such as ``"Sinistral-Normal"``.

    Returns:
        ``sinistral``, ``dextral``, ``strike-slip``, ``normal``, ``reverse``, a lateral and dip pair such as
        ``dextral-reverse``, ``subduction-thrust``, ``spreading-ridge`` or ``None`` when the text says neither.
    """
    if not isinstance(value, str):
        return None
    text = value.lower()
    if "subduction" in text:
        return "subduction-thrust"
    if "ridge" in text:
        return "spreading-ridge"
    lateral = ("sinistral" if any(k in text for k in ("sinistr", "sinestr", "left", "izquierd"))
               else "dextral" if any(k in text for k in ("dextr", "right", "derech")) else "")
    normal = any(k in text for k in ("normal", "extens"))
    reverse = any(k in text for k in ("reverse", "thrust", "inversa", "inverso", "compres", "cabalg"))
    dip = "normal" if normal and not reverse else "reverse" if reverse and not normal else ""
    if lateral or dip:
        return "-".join(p for p in (lateral, dip) if p)
    return "strike-slip" if any(k in text for k in ("strike", "lateral", "transcurr")) else None


def standardize(table: gpd.GeoDataFrame, mapping: Mapping[str, str], source: str) -> gpd.GeoDataFrame:
    """Add the common columns to a fault table and keep the published ones.

    Args:
        table: Fault lines with a coordinate system.
        mapping: ``{common column: published column}``. Columns of ``schema.json``; the minimum and maximum of a
            ranged column are read from a ``"(best,min,max)"`` value or mapped on their own (``dip_deg_min``).
        source: Name of the source.

    Returns:
        EPSG:4326 table with ``source``, the columns of ``schema.json`` and the published columns.

    Raises:
        ValueError: The table has no coordinate system or a mapped column is missing.
    """
    if table.crs is None:
        raise ValueError("the fault table has no coordinate system")
    missing = [c for c in mapping.values() if c not in table.columns]
    if missing:
        raise ValueError(f"columns not in the table: {missing}")
    table = table.to_crs(4326).reset_index(drop=True)
    new = {"source": pd.Series(source, index=table.index)}
    for name, field in SCHEMA.items():
        raw = table[mapping[name]] if name in mapping else pd.Series(None, index=table.index, dtype=object)
        if name in TRIPLES:
            parts = np.array([parse_triple(v) for v in raw], float).reshape(len(table), 3)
            new[name] = pd.Series(parts[:, 0], index=table.index)
            for k, suffix in ((1, "_min"), (2, "_max")):
                own = mapping.get(name + suffix)
                new[name + suffix] = pd.to_numeric(table[own], errors="coerce") if own else pd.Series(parts[:, k], index=table.index)
        elif name == "slip_sense":
            new[name] = pd.Series([slip_sense(v) for v in raw], index=table.index, dtype=object)
        elif name == "dip_direction_deg":
            new[name] = raw.map(direction_deg).astype(float)
        else:
            new[name] = pd.Series([None if pd.isna(v) else v for v in raw], index=table.index, dtype=object)
    if "fault_id" not in mapping:
        new["fault_id"] = pd.Series([f"{source}/{i}" for i in table.index], index=table.index, dtype=object)
    kept = table.drop(columns=[c for c in new if c in table.columns] + [table.geometry.name])
    geometry = shapely.force_2d(table.geometry.to_numpy())
    return gpd.GeoDataFrame(pd.concat([pd.DataFrame(new), kept], axis=1), geometry=geometry, crs=4326)


def read_faults(path: Union[str, Path], mapping: Optional[Mapping[str, str]] = None, source: str = "local", aoi: Any = None,
                layer: Optional[str] = None) -> gpd.GeoDataFrame:
    """Your own fault map in the common columns.

    Args:
        path: Vector file (shapefile, GeoPackage, GeoJSON...).
        mapping: ``{common column: column of the file}``, see :func:`standardize`.
        source: Name of the source.
        aoi: Keep the lines that intersect the box of this area.
        layer: Layer of a file with several.

    Returns:
        The table of :func:`standardize`.
    """
    table = standardize(gpd.read_file(path, layer=layer), mapping or {}, source)
    if aoi is not None:
        table = table[table.intersects(shapely.box(*bounds_of(aoi)))].reset_index(drop=True)
    return table
