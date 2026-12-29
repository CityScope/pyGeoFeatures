"""Geometries of OpenStreetMap ways and relations."""
from __future__ import annotations

from typing import Mapping

import numpy as np
import polars as pl
import shapely

#: keys that make a closed way an area (https://wiki.openstreetmap.org/wiki/Key:area); ``area=no`` keeps it a line
AREA_KEYS = ("building", "landuse", "leisure", "amenity", "shop", "tourism", "natural", "healthcare", "office", "place", "boundary", "public_transport", "historic", "craft", "sport")


def way_area(line: shapely.LineString, tags: Mapping) -> shapely.Geometry:
    """A way as an area when it is closed and its tags make it one, else the line.

    Args:
        line: The way.
        tags: Its tags.

    Returns:
        Polygon or the line.
    """
    area = line.is_closed and len(line.coords) >= 4 and tags.get("area") != "no" and (tags.get("area") == "yes" or any(k in tags for k in AREA_KEYS))
    return shapely.Polygon(line.coords) if area else line


def way_lines(points: pl.DataFrame) -> dict:
    """``{way id: line}`` of the ways with two points or more."""
    points = points.filter(pl.len().over("way_id") >= 2)
    if points.is_empty():
        return {}
    index = points["way_id"].rle_id().to_numpy().astype(np.int64)
    return dict(zip(points["way_id"].rle().struct.field("value").to_list(), shapely.linestrings(points.select("lon", "lat").to_numpy(), indices=index)))


def rings(lines: list):
    """The area enclosed by the lines, None when they do not close."""
    if not lines:
        return None
    faces = shapely.get_parts(shapely.polygonize([shapely.node(shapely.union_all(lines))]))
    return shapely.union_all(faces) if len(faces) else None


def relation_geometry(members: list, lines: dict, nodes: dict):
    """A relation as an area when its outer ways close, else as the collection of its lines and points."""
    ways = [(role, lines[ref]) for kind, ref, role in members if kind == "way" and ref in lines]
    outer = rings([g for role, g in ways if role != "inner"])
    if outer is not None:
        inner = rings([g for role, g in ways if role == "inner"])
        return outer if inner is None else shapely.difference(outer, inner)
    points = [shapely.Point(nodes[ref]) for kind, ref, _ in members if kind == "node" and ref in nodes]
    if ways:
        return shapely.MultiLineString([g for _, g in ways])
    return shapely.MultiPoint(points) if points else None
