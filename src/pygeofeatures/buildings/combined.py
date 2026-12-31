"""Footprints and heights of every source of an area, combined by priority.

Order: the official cadasters of the country, Overture, OpenStreetMap, GlobalBuildingAtlas, Microsoft. Layers of your own go first unless
placed elsewhere.

* Footprints: :func:`pygeofeatures.priority.combine` with the rule ``"touch"``.
* Heights and floors: the value of the best source whose building matches the footprint. Unknown stays null. Their order is that of
  :func:`~pygeofeatures.buildings.heights.complete_heights`, with GEM-15 before GlobalBuildingAtlas.

    from pygeofeatures.buildings import load_buildings_by_priority
    b = load_buildings_by_priority(aoi)
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from pygeofeatures.buildings import BY_COUNTRY, COLUMNS, NO_FOOTPRINT, SOURCES, covers, load
from pygeofeatures.buildings.gaps import GapRule, in_areas
from pygeofeatures.buildings.heights import FLOOR_HEIGHT_RANGE_M, HEIGHT_ORDER, WORLDWIDE, complete_heights, remove_overlaps, single_layer, source_values
from pygeofeatures.buildings.own import Layer, OwnLayer, own_layer
from pygeofeatures.buildings.refine import check_options, refine
from pygeofeatures.buildings.unmix import gem15_heights
from pygeofeatures.buildings.worldwide import ghsl_height
from pygeofeatures.priority import combine, local_crs

logger = logging.getLogger(__name__)
RASTERS = ("gem15", "ghsl")   # heights without footprints
EDGE_M = 100.0   # read around the area, so that a footprint on its edge is compared with its copies in the other sources


def _country_of(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]]) -> Optional[str]:
    """ISO3 code at a point of the area, ``None`` when it cannot be found."""
    from geohierarchy.geocoding import get_country_region

    point = aoi.to_crs(4326).union_all().representative_point()
    try:
        folder = None if cache_dir is None else Path(cache_dir) / "geocoding"
        return get_country_region(point.y, point.x, "alpha_3", get_region=False, cache_dir=folder) or None
    except Exception as exc:  # noqa: BLE001 -- without a country the worldwide sources still work
        logger.warning("country of the area not found, no cadaster used: %s: %s", type(exc).__name__, str(exc)[:200])
        return None


def _source_order(aoi: gpd.GeoDataFrame, country: Optional[str], sources: Optional[Sequence[str]], cache_dir: Optional[Union[str, Path]],
                  own: Sequence[str] = ()) -> List[str]:
    """Sources and own layers to read, best first; own layers not named in ``sources`` go first."""
    if sources is None:
        country = country or _country_of(aoi, cache_dir)
        here = Path(__file__).resolve().parent
        official = [s for s in BY_COUNTRY.get(country, []) if (here / SOURCES[s].replace(".", "/") / "loader.py").is_file()]
        sources = list(dict.fromkeys([*official, *WORLDWIDE]))
    unknown = [s for s in sources if s not in SOURCES and s not in own]
    if unknown:
        raise ValueError(f"unknown building sources {unknown}; known: {sorted(SOURCES)}")
    sources = [*(n for n in own if n not in sources), *sources]
    return [s for s in dict.fromkeys(sources) if s in own or (s not in NO_FOOTPRINT and covers(s, aoi))]


def _polygons_only(buildings: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Valid polygons; they can overlap."""
    b = buildings[buildings.geometry.notna() & ~buildings.geometry.is_empty].copy()
    b["geometry"] = b.geometry.make_valid()
    mixed = b.geom_type == "GeometryCollection"
    if mixed.any():
        b.loc[mixed, "geometry"] = [shapely.union_all([p for p in shapely.get_parts(g) if "Polygon" in p.geom_type]) for g in b.geometry[mixed]]
    return b[b.geom_type.isin(["Polygon", "MultiPolygon"]) & ~b.geometry.is_empty].reset_index(drop=True)


def _read(source: str, aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]]) -> gpd.GeoDataFrame:
    """One source; GlobalBuildingAtlas without its filled heights, and only the area of its tiles."""
    if source == "gba":
        from pygeofeatures.buildings.worldwide.gba import loader

        return loader.load(aoi, cache_dir=cache_dir, fill=False, whole_tiles=False)
    return load(source, aoi, cache_dir)


def _load_tables(aoi: gpd.GeoDataFrame, order: Sequence[str], cache_dir: Optional[Union[str, Path]],
                 own: Optional[Mapping[str, gpd.GeoDataFrame]] = None) -> Tuple[Dict[str, gpd.GeoDataFrame], Dict[str, str]]:
    """``{source: polygons}`` in order, and ``{source: error}`` of those that failed."""
    tables: Dict[str, gpd.GeoDataFrame] = {}
    errors: Dict[str, str] = {}
    for source in order:
        if own and source in own:
            tables[source] = _polygons_only(own[source])
            continue
        try:
            tables[source] = _polygons_only(_read(source, aoi, cache_dir))
        except Exception as exc:  # noqa: BLE001 -- a source that is down must not lose the others
            errors[source] = f"{type(exc).__name__}: {str(exc)[:200]}"
            logger.warning("source %s not used: %s", source, errors[source])
    return tables, errors


def _join(tables: Mapping[str, gpd.GeoDataFrame], errors: Mapping[str, str], buffer_m: float,
          notes: Optional[Mapping[str, Mapping[str, object]]] = None) -> gpd.GeoDataFrame:
    """The footprints of the tables by priority, with the report of every source."""
    out = combine(tables, buffer_m, rule="touch")
    report = out.attrs["sources"]
    report.update({s: {"read": 0, "added": 0, "error": e} for s, e in errors.items()})
    for source, values in (notes or {}).items():
        row = report.setdefault(source, {"read": 0, "added": 0})
        row["read"] += values.get("vetoed", 0) + values.get("outside_gaps", 0)   # removed rows were read too
        row.update(values)
    if not len(out):
        empty = gpd.GeoDataFrame({c: [] for c in COLUMNS}, geometry=[], crs=4326)
        empty.attrs = out.attrs
        return empty
    return out


def _widen(aoi: gpd.GeoDataFrame, margin_m: float = EDGE_M) -> gpd.GeoDataFrame:
    """The area with a margin, EPSG:4326."""
    crs = local_crs([aoi])
    return gpd.GeoDataFrame(geometry=[shapely.buffer(aoi.to_crs(crs).union_all(), margin_m)], crs=crs).to_crs(4326)


def _cut(buildings: gpd.GeoDataFrame, aoi: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """The footprints whose inner point is in the area, with ``added`` of the report counted again."""
    if not len(buildings):
        return buildings
    inside = in_areas(buildings, aoi)
    out = buildings[inside].reset_index(drop=True)
    out.attrs = buildings.attrs
    added = out["source"].value_counts()
    for source, row in out.attrs["sources"].items():
        row["added"] = int(added.get(source, 0))
    return out


def _collect(aoi: gpd.GeoDataFrame, country: Optional[str], sources: Optional[Sequence[str]], buffer_m: float,
             cache_dir: Optional[Union[str, Path]], own: Optional[Mapping[str, Union[Layer, OwnLayer]]], gaps: Union[bool, GapRule],
             veto: Union[bool, Sequence[str]], veto_overlap: float,
             keep_source_values: bool, heights: bool = False) -> Tuple[gpd.GeoDataFrame, Dict[str, gpd.GeoDataFrame]]:
    """The combined footprints, and the whole table of every source for the heights. ``heights`` adds the tables of the rasters asked for."""
    rasters = [r for r in RASTERS if heights and (r == "gem15" if sources is None else r in sources)]
    sources = None if sources is None else [s for s in sources if s not in RASTERS]
    own = own or {}
    taken = [n for n in own if n in SOURCES or n in ("cadaster", *RASTERS)]
    if taken:
        raise ValueError(f"names of own layers already in use: {taken}")
    check_options(list(own), veto, veto_overlap, gaps)
    given = {name: v if isinstance(v, OwnLayer) else OwnLayer(v) for name, v in own.items()}
    wide = _widen(aoi)
    layers = {name: own_layer(v.data, name, wide, country, columns=v.columns, id_column=v.id_column, keep_columns=v.keep_columns)
              for name, v in given.items()}
    order = _source_order(aoi, country, sources, cache_dir, list(own))
    tables, errors = _load_tables(wide, order, cache_dir, layers)
    layers_only = {s: single_layer(t) for s, t in tables.items()}
    kept, notes = refine(layers_only, order, list(own), wide, veto, veto_overlap, gaps, buffer_m, cache_dir, inside=aoi)
    joined = _join(kept, errors, buffer_m, notes)
    for raster in rasters if len(joined) else ():
        try:   # with the margin, because buildings that share a pixel of GEM-15 are solved together
            tables[raster] = joined[["geometry"]].assign(height_m=source_heights(joined, raster, cache_dir))
        except Exception as exc:  # noqa: BLE001 -- a source that is down must not lose the others
            joined.attrs["sources"][raster] = {"read": 0, "added": 0, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            logger.warning("source %s not used: %s", raster, exc)
    out = _cut(joined, aoi)
    return source_values(out, tables) if keep_source_values else out, tables


def load_footprints(aoi: gpd.GeoDataFrame, country: Optional[str] = None, sources: Optional[Sequence[str]] = None, buffer_m: float = 5.0,
                    cache_dir: Optional[Union[str, Path]] = None, *, own: Optional[Mapping[str, Union[Layer, OwnLayer]]] = None,
                    gaps: Union[bool, GapRule] = False, veto: Union[bool, Sequence[str]] = False,
                    veto_overlap: float = 0.5, keep_source_values: bool = False) -> gpd.GeoDataFrame:
    """Building footprints of an area from every source, best first.

    A footprint of a worse source is added only when it does not touch any better footprint plus ``buffer_m``.

    Args:
        aoi: Area of interest.
        country: ISO3 code that selects the cadasters; ``None`` = found from the area (Nominatim).
        sources: Keys of ``SOURCES`` and names of ``own`` in order of priority; ``None`` = cadasters of the country, Overture, OSM, GBA,
            Microsoft.
        buffer_m: Buffer around the better footprints, in metres.
        cache_dir: Cache folder; ``None`` = the package's cache.
        own: ``{name: GeoDataFrame, file or OwnLayer}`` of your footprints (:func:`~pygeofeatures.buildings.own.own_layer`); use
            :class:`~pygeofeatures.buildings.own.OwnLayer` to map columns or keep yours. A layer not named in ``sources`` goes first.
        gaps: With ``own``, the sources below your first layer only add footprints in cells where your layers seem incomplete. ``True``
            or a :class:`~pygeofeatures.buildings.gaps.GapRule`.
        veto: Drop footprints lying on non-building areas that a better source maps (Overture, OSM). ``True`` = every area type, or a list of
            :data:`~pygeofeatures.buildings.areas.AREA_TYPES`.
        veto_overlap: With ``veto``, largest share of a footprint on such areas that is accepted.
        keep_source_values: Add the values of every source (:func:`source_values`).

    Returns:
        Unified schema with ``source``; heights and floors are those of the source of each footprint. A building belongs to the area when its
        inner point is in it. ``attrs["sources"]`` holds, per source, the buildings read (with a margin of 100 m) and added or the error, and with the options ``vetoed``, ``areas_error``, ``outside_gaps``, ``gap_cells`` and
        ``gap_areas``.

    Raises:
        ValueError: Unknown source or area type, a name of ``own`` already in use, or ``gaps`` without ``own``.
    """
    return _collect(aoi, country, sources, buffer_m, cache_dir, own, gaps, veto, veto_overlap, keep_source_values)[0]


def load_buildings_by_priority(aoi: gpd.GeoDataFrame, country: Optional[str] = None, sources: Optional[Sequence[str]] = None,
                               buffer_m: float = 5.0, cache_dir: Optional[Union[str, Path]] = None, min_buildings: int = 50,
                               floor_height_m: float = 3.0, *, own: Optional[Mapping[str, Union[Layer, OwnLayer]]] = None,
                               gaps: Union[bool, GapRule] = False, veto: Union[bool, Sequence[str]] = False,
                               veto_overlap: float = 0.5, keep_source_values: bool = False) -> gpd.GeoDataFrame:
    """:func:`load_footprints` and :func:`complete_heights`, each source read once.

    Footprints removed by ``veto`` or ``gaps`` still give their heights to the footprints that match them.

    Args:
        aoi: Area of interest.
        country: See :func:`load_footprints`.
        sources: See :func:`load_footprints`. ``"gem15"`` and ``"ghsl"`` can also be named, they only give heights. ``None`` uses GEM-15.
        buffer_m: See :func:`load_footprints`.
        cache_dir: See :func:`load_footprints`.
        min_buildings: See :func:`complete_heights`.
        floor_height_m: See :func:`complete_heights`.
        own: See :func:`load_footprints`.
        gaps: See :func:`load_footprints`.
        veto: See :func:`load_footprints`.
        veto_overlap: See :func:`load_footprints`.
        keep_source_values: See :func:`load_footprints`.

    Returns:
        The footprints with heights and floors.
    """
    footprints, tables = _collect(aoi, country, sources, buffer_m, cache_dir, own, gaps, veto, veto_overlap, keep_source_values, heights=True)
    return complete_heights(footprints, tables, min_buildings, floor_height_m, own=list(own or {}))


def source_heights(footprints: gpd.GeoDataFrame, source: str, cache_dir: Optional[Union[str, Path]] = None) -> np.ndarray:
    """Height that one source gives to footprints you already have.

    A building of the source matches a footprint when it covers at least half of it. For ``"gem15"`` give all the buildings of the area,
    because it solves neighbours together.

    Args:
        footprints: Footprints (with a CRS).
        source: ``"gem15"``, ``"ghsl"`` (average of a cell of about 100 m) or a key of ``SOURCES``.
        cache_dir: Cache folder; ``None`` = the package's cache.

    Returns:
        Height in metres per footprint, NaN where the source has none.

    Raises:
        ValueError: Unknown source, or no data of GEM-15 is published for the area.
    """
    if source not in RASTERS and source not in SOURCES:
        raise ValueError(f"unknown building source {source!r}; known: {RASTERS}, {sorted(SOURCES)}")
    if not len(footprints):
        return np.empty(0)
    if source == "gem15":
        return gem15_heights(footprints, cache_dir)
    if source == "ghsl":
        return ghsl_height.heights(footprints, cache_dir)
    area = gpd.GeoDataFrame(geometry=[shapely.box(*footprints.to_crs(4326).total_bounds)], crs=4326)
    values = source_values(footprints[[footprints.geometry.name]], {source: _polygons_only(_read(source, _widen(area), cache_dir))})
    column = f"{source}_height_m"
    return values[column].to_numpy(float) if column in values else np.full(len(footprints), np.nan)


__all__ = ["WORLDWIDE", "HEIGHT_ORDER", "FLOOR_HEIGHT_RANGE_M", "remove_overlaps", "source_values", "source_heights", "load_footprints", "complete_heights", "load_buildings_by_priority"]
