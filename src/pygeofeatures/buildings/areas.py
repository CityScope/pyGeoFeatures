"""Areas that Overture Maps and OpenStreetMap map as something other than a building: water, parks, parking, roads, rail ...

Polygons are taken by class or tag. Roads, railways, waterways and runways mapped as lines are buffered to a corridor of the usual width of their
class; in OpenStreetMap a ``width`` or ``lanes`` tag replaces it. Tunnels are left out. Footways, paths, cycleways and tracks are not roads here,
they run between buildings. Residential, commercial and industrial land is not an area of this kind, buildings stand there.

Classes: https://docs.overturemaps.org/schema/ and https://wiki.openstreetmap.org/wiki/Map_features
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import geopandas as gpd
import numpy as np
import shapely

from pygeofeatures import overture
from pygeofeatures.osm import load_features
from pygeofeatures.priority import local_crs
from pygeofeatures.transport.overture_segments import highway_of, stretches

#: corridor width in metres per road class (``highway`` of OpenStreetMap)
ROAD_WIDTH_M = {"motorway": 12.0, "trunk": 12.0, "primary": 9.0, "secondary": 8.0, "tertiary": 7.0, "motorway_link": 8.0, "trunk_link": 8.0,
                "primary_link": 6.5, "secondary_link": 6.0, "tertiary_link": 5.5, "residential": 6.0, "unclassified": 6.0, "living_street": 5.0,
                "service": 3.5}
RAIL_WIDTH_M = {"rail": 7.0, "standard_gauge": 7.0, "narrow_gauge": 6.0, "light_rail": 6.0, "tram": 4.5, "funicular": 4.0, "monorail": 4.0}
WATERWAY_WIDTH_M = {"river": 12.0, "canal": 10.0, "stream": 3.0, "drain": 3.0, "ditch": 2.0}
AIRFIELD_WIDTH_M = {"runway": 45.0, "taxiway": 20.0}
MAX_WIDTH_M = 24.0   # limit of a tagged road or rail width, against wrong tags
MAX_AIRFIELD_WIDTH_M = 60.0

#: area type -> OpenStreetMap ``{key: values}`` of its polygons
_OSM = {
    "water": {"natural": ("water", "bay"), "landuse": ("basin", "reservoir"), "leisure": ("swimming_pool",), "amenity": ("fountain",)},
    "wetland": {"natural": ("wetland",)},
    "beach": {"natural": ("beach", "sand")},
    "park": {"leisure": ("park", "garden", "common", "dog_park", "recreation_ground", "nature_reserve"), "landuse": ("recreation_ground",)},
    "green": {"landuse": ("grass", "meadow", "village_green", "flowerbed", "greenfield"), "natural": ("grassland", "scrub")},
    "sports": {"leisure": ("pitch", "track", "golf_course")},
    "playground": {"leisure": ("playground",)},
    "parking": {"amenity": ("parking", "parking_space")},
    "cemetery": {"landuse": ("cemetery",), "amenity": ("grave_yard",)},
    "farmland": {"landuse": ("farmland", "orchard", "vineyard")},
    "airfield": {"aeroway": ("runway", "taxiway", "apron", "helipad")},
    "quarry": {"landuse": ("quarry", "landfill")},
    "rock": {"natural": ("bare_rock",)},
}
#: area type -> Overture ``{theme: classes}`` of its polygons; every ``water`` polygon but swimming pools is water too
_OVERTURE = {
    "water": {},
    "wetland": {"land": ("wetland", "mangrove", "marsh", "swamp")},
    "beach": {"land": ("sand", "beach")},
    "park": {"land_use": ("park", "garden", "dog_park", "recreation_ground")},
    "green": {"land_use": ("grass", "village_green"), "land": ("grass", "grassland")},
    "sports": {"land_use": ("pitch", "golf_course", "track")},
    "playground": {"land_use": ("playground",)},
    "plaza": {"land_use": ("pedestrian", "plaza")},
    "parking": {"land_use": ("parking",), "infrastructure": ("parking",)},
    "cemetery": {"land_use": ("cemetery",)},
    "airfield": {"infrastructure": ("runway", "taxiway", "apron", "helipad")},
    "rock": {"land": ("bare_rock", "rock", "reef", "glacier")},
}
#: OpenStreetMap line key -> (area type, widths, width limit)
_LINES = {"highway": ("road", ROAD_WIDTH_M, MAX_WIDTH_M), "railway": ("railway", RAIL_WIDTH_M, MAX_WIDTH_M),
          "waterway": ("water", WATERWAY_WIDTH_M, MAX_WIDTH_M), "aeroway": ("airfield", AIRFIELD_WIDTH_M, MAX_AIRFIELD_WIDTH_M)}
#: every area type that can be asked
AREA_TYPES = ("water", "wetland", "beach", "park", "green", "sports", "playground", "plaza", "parking", "cemetery", "farmland", "airfield",
              "quarry", "rock", "road", "railway")
#: sources that map such areas
AREA_SOURCES = ("overture", "osm")

Parts = List[Tuple[str, shapely.Geometry]]
Folder = Optional[Union[str, Path]]


def _overture_polygons(aoi: gpd.GeoDataFrame, types: Sequence[str], cache_dir: Folder) -> Parts:
    """``(type, polygon)`` of the Overture land use, land, water and infrastructure."""
    out: Parts = []
    for theme in ("land_use", "land", "water", "infrastructure"):
        classes = {c: t for t in types for c in _OVERTURE.get(t, {}).get(theme, ())}
        if not classes and not (theme == "water" and "water" in types):
            continue
        table = overture.load(theme, aoi, ["subtype", "class"], cache_dir)
        table = table[table.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
        for subtype, cls, geometry in zip(table["subtype"], table["class"], table.geometry):
            if theme == "water":
                kind = None if subtype == "physical" or cls == "swimming_pool" else "water"
            else:
                kind = classes.get(cls)
            if kind:
                out.append((kind, geometry))
    return out


def _overture_lines(aoi: gpd.GeoDataFrame, types: Sequence[str], cache_dir: Folder) -> Tuple[List[str], list, List[float]]:
    """Type, line and width of the Overture road and rail segments outside tunnels."""
    kinds, lines, widths = [], [], []
    if "road" not in types and "railway" not in types:
        return kinds, lines, widths
    t = overture.load("segment", aoi, ["subtype", "class", "subclass", "road_flags", "rail_flags"], cache_dir)
    for subtype, cls, subclass, road, rail, line in zip(t["subtype"], t["class"], t["subclass"], t["road_flags"], t["rail_flags"], t.geometry):
        if subtype == "road" and "road" in types:
            kind, flags, width = "road", road, ROAD_WIDTH_M.get(highway_of(cls, subclass, road))
        elif subtype == "rail" and "railway" in types:
            kind, flags, width = "railway", rail, RAIL_WIDTH_M.get(cls)
        else:
            continue
        if not width:
            continue
        for piece, on in stretches(line, flags, ("is_tunnel",)):
            if "is_tunnel" not in on:
                kinds.append(kind)
                lines.append(piece)
                widths.append(width)
    return kinds, lines, widths


def _corridors(kinds: Sequence[str], lines: Sequence[shapely.Geometry], widths: Sequence[float]) -> Parts:
    """Lines (EPSG:4326) as polygons of full width ``widths`` in metres."""
    if not len(lines):
        return []
    series = gpd.GeoSeries(list(lines), crs=4326)
    metric = series.to_crs(local_crs([gpd.GeoDataFrame(geometry=series)]))
    wide = gpd.GeoSeries(shapely.buffer(metric.to_numpy(), np.asarray(widths) / 2, cap_style="flat"), crs=metric.crs).to_crs(4326)
    return list(zip(kinds, wide))


def _width(default: float, tags: dict, limit: float) -> float:
    """Width of a line: its ``width`` tag, else the default or 3 m per lane when wider."""
    from pygeofeatures.buildings.worldwide.osm.loader import parse_count, parse_height

    width = parse_height(tags.get("width"))
    if width > 0:
        return min(width, limit)
    lanes = parse_count(tags.get("lanes"))
    return min(max(default, 3.0 * lanes) if lanes > 0 else default, limit)


def _osm_table(groups: List[dict], aoi: gpd.GeoDataFrame) -> Tuple[List[dict], np.ndarray]:
    """Tags and geometries of the OpenStreetMap ways and relations with any of the tags."""
    found = load_features(groups, aoi, elements=("way", "relation"))
    geometry = shapely.from_wkb(found["geometry"].to_numpy()) if len(found) else np.array([], dtype=object)
    return [json.loads(t) for t in found["tags"]], geometry


def _osm_polygons(aoi: gpd.GeoDataFrame, types: Sequence[str]) -> Parts:
    """``(type, polygon)`` of the OpenStreetMap areas without a ``building`` tag."""
    table: Dict[Tuple[str, str], str] = {(k, v): t for t in types for k, values in _OSM.get(t, {}).items() for v in values}
    if not table:
        return []
    keys: Dict[str, List[str]] = {}
    for key, value in table:
        keys.setdefault(key, []).append(value)
    out: Parts = []
    for tags, geometry in zip(*_osm_table([{k: v} for k, v in keys.items()], aoi)):
        kind = next((table[k, tags[k]] for k in keys if (k, tags.get(k)) in table), None)
        if kind and "building" not in tags and geometry.geom_type in ("Polygon", "MultiPolygon"):
            out.append((kind, geometry))
    return out


def _osm_lines(aoi: gpd.GeoDataFrame, types: Sequence[str]) -> Tuple[List[str], list, List[float]]:
    """Type, line and width of the OpenStreetMap roads, rails, waterways and runways outside tunnels."""
    wanted = {k: v for k, v in _LINES.items() if v[0] in types}
    kinds, lines, widths = [], [], []
    if not wanted:
        return kinds, lines, widths
    for tags, geometry in zip(*_osm_table([{k: list(v[1])} for k, v in wanted.items()], aoi)):
        if tags.get("tunnel", "no") != "no":
            continue
        for key, (kind, table, limit) in wanted.items():
            default = table.get(tags.get(key))
            if default:
                kinds.append(kind)
                lines.append(shapely.boundary(geometry) if shapely.get_dimensions(geometry) == 2 else geometry)
                widths.append(_width(default, tags, limit))
                break
    return kinds, lines, widths


def non_building_areas(source: str, aoi: gpd.GeoDataFrame, types: Optional[Sequence[str]] = None, cache_dir: Folder = None) -> gpd.GeoDataFrame:
    """The areas of one source where no building is expected.

    Args:
        source: One of :data:`AREA_SOURCES`.
        aoi: Area of interest.
        types: Area types of :data:`AREA_TYPES`; ``None`` = all.
        cache_dir: Cache folder of Overture; OpenStreetMap stays in the ``osm`` cache.

    Returns:
        ``area_type``, ``source`` and polygons (EPSG:4326). A type that the source does not map has no rows.

    Raises:
        ValueError: Unknown source or type.
    """
    if source not in AREA_SOURCES:
        raise ValueError(f"source must be one of {AREA_SOURCES}, got {source!r}")
    types = AREA_TYPES if types is None else tuple(types)
    unknown = [t for t in types if t not in AREA_TYPES]
    if unknown:
        raise ValueError(f"unknown area types {unknown}; known: {AREA_TYPES}")
    if source == "overture":
        parts = _overture_polygons(aoi, types, cache_dir) + _corridors(*_overture_lines(aoi, types, cache_dir))
    else:
        parts = _osm_polygons(aoi, types) + _corridors(*_osm_lines(aoi, types))
    geometry = shapely.make_valid(np.array([g for _, g in parts], dtype=object))
    return gpd.GeoDataFrame({"area_type": [t for t, _ in parts], "source": [source] * len(parts)}, geometry=list(geometry), crs=4326)


__all__ = ["AREA_TYPES", "AREA_SOURCES", "ROAD_WIDTH_M", "RAIL_WIDTH_M", "WATERWAY_WIDTH_M", "AIRFIELD_WIDTH_M", "non_building_areas"]
