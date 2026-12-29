"""Features from the Overpass API, for very small areas without an extract on disk.

Calls are at least ``MIN_INTERVAL_S`` apart and every answer is kept on disk.
Query language: https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional, Sequence

import polars as pl
import requests
import shapely

from ..cache import osm_folder
from .geometry import relation_geometry, way_area
from .geometry_table import features_table

URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "pygeofeatures"
MIN_INTERVAL_S = 0.5
ATTEMPTS = 3
_RETRY_STATUS = (429, 502, 503, 504)
logger = logging.getLogger(__name__)


class _Throttle:
    """Keeps calls apart in time."""

    def __init__(self) -> None:
        self.lock, self.last = threading.Lock(), 0.0

    def wait(self) -> None:
        """Sleep until ``MIN_INTERVAL_S`` after the previous call."""
        with self.lock:
            time.sleep(max(0.0, self.last + MIN_INTERVAL_S - time.monotonic()))
            self.last = time.monotonic()


_THROTTLE = _Throttle()


def overpass_features(groups: Sequence[dict], box: tuple, elements: Sequence[str], folder: Optional[str] = None, keep: bool = True) -> pl.DataFrame:
    """The features with some tags in a box, as `load_features` returns them.

    Args:
        groups: ``{key: value | [values] | "*"}`` mappings; any of them.
        box: ``(west, south, east, north)`` in EPSG:4326.
        elements: Which of ``node``, ``way`` and ``relation``.
        folder: Cache folder; None = the ``osm`` cache folder.
        keep: Keep the answer and use it the next time.

    Returns:
        ``osm_type``, ``osm_id``, ``tags`` (JSON) and ``geometry`` (WKB).

    Raises:
        requests.HTTPError: The server refuses or keeps failing.
    """
    query = build_query(groups, box, elements)
    file = Path(folder or osm_folder()) / "overpass" / f"{hashlib.sha1(query.encode()).hexdigest()[:20]}.json"
    if keep and file.is_file():
        answer = json.loads(file.read_text(encoding="utf-8"))
    else:
        answer = _ask(query)
        if keep:
            file.parent.mkdir(parents=True, exist_ok=True)
            part = file.with_suffix(f".{os.getpid()}.part")
            part.write_text(json.dumps(answer), encoding="utf-8")
            part.replace(file)
    return _to_table(answer["elements"], elements, box)


def build_query(groups: Sequence[dict], box: tuple, elements: Sequence[str]) -> str:
    """The Overpass QL of a request: elements in the box, and areas that hold its centre.

    Args:
        groups: See `overpass_features`.
        box: ``(west, south, east, north)``.
        elements: Which of ``node``, ``way`` and ``relation``.

    Returns:
        The query.
    """
    west, south, east, north = box
    bbox = f"({south},{west},{north},{east})"
    parts = []
    for group in groups:
        filters = "".join(_tag_filter(key, value) for key, value in group.items())
        for element in elements:
            parts.append(f"{element}{filters}{bbox};")
            if element != "node":
                parts.append(f"{element}{filters}(pivot.a);")
    if not parts:
        raise ValueError("no tags or elements given")
    centre = f"is_in({(south + north) / 2},{(west + east) / 2})->.a;"
    return f"[out:json][timeout:60];{centre}({''.join(parts)});out geom;"


def _quote(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _tag_filter(key: str, value: object) -> str:
    if value is None or value is True or value == "*":
        return f"[{_quote(key)}]"
    if isinstance(value, str):
        return f"[{_quote(key)}={_quote(value)}]"
    return f"[{_quote(key)}~{_quote('^(' + '|'.join(re.escape(str(v)) for v in value) + ')$')}]"


def _ask(query: str) -> dict:
    for attempt in range(1, ATTEMPTS + 1):
        _THROTTLE.wait()
        response = requests.post(URL, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=90)
        if response.status_code in _RETRY_STATUS and attempt < ATTEMPTS:
            logger.warning("Overpass answered %s; retrying", response.status_code)
            time.sleep(10 * attempt)
            continue
        response.raise_for_status()
        answer = response.json()
        if "runtime error" in answer.get("remark", ""):
            raise requests.HTTPError(f"Overpass: {answer['remark']}")
        return answer


def _line(points: Optional[list]) -> Optional[shapely.LineString]:
    xy = [(p["lon"], p["lat"]) for p in points or [] if p]
    return shapely.LineString(xy) if len(xy) >= 2 else None


def _geometry(element: dict) -> Optional[shapely.Geometry]:
    kind = element["type"]
    if kind == "node":
        return shapely.Point(element["lon"], element["lat"])
    if kind == "way":
        line = _line(element.get("geometry"))
        return None if line is None else way_area(line, element.get("tags", {}))
    members, lines, nodes = [], {}, {}
    for m in element.get("members", []):
        members.append((m["type"], m["ref"], m.get("role", "")))
        if m["type"] == "way" and (line := _line(m.get("geometry"))) is not None:
            lines[m["ref"]] = line
        elif m["type"] == "node" and "lat" in m:
            nodes[m["ref"]] = (m["lon"], m["lat"])
    return relation_geometry(members, lines, nodes)


def _to_table(found: list, elements: Sequence[str], box: tuple) -> pl.DataFrame:
    geometry, tags = {}, {}
    for element in found:
        if element["type"] not in elements or not element.get("tags"):
            continue
        shape = _geometry(element)
        if shape is not None:
            key = element["type"], element["id"]
            geometry[key], tags[key] = shape, element["tags"]
    return features_table(geometry, tags, box)
