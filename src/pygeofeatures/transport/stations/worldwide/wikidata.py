"""Stations of an area from Wikidata.

Opening: the earliest value of P1619 (opening) and P729 (service entry), else of P571 (inception: may be the building, years before any service), of any rank but deprecated. Closing: P3999, else P576; one followed by a new opening is ignored.

A value marked as a rebuild or reopening is not an opening, nor is the only opening year of an item under reconstruction.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Iterable, Optional, Union

import geopandas as gpd
import numpy as np
import shapely

from ....clients import SparqlClient
from ....osm.areas import bounds
from ...dates import earliest
from ..table import MODES, station_table

#: classes of each mode; subclasses count
CLASSES = {"rail": ("Q55488", "Q55678"), "metro": ("Q928830",), "tram": ("Q2175765",), "bus": ("Q953806", "Q494829")}
#: a class under these is not ``rail``, although it is a subclass of railway station
_NOT_RAIL = ("Q928830", "Q2175765")
_OPENING = ("P1619", "P729", "P571")
_PROPERTIES = (*_OPENING, "P3999", "P576")
#: renovation, reconstruction, rebuilding, reopening, relocation
_REBUILD = ("Q2144402", "Q2478058", "Q52385658", "Q16571590", "Q2918584")
#: state of use "under reconstruction"
_UNDER_WORKS = "Q63187954"
#: side of the largest box asked at once, in degrees: the service cuts the answer of a longer query
_BOX_DEG = 5.0


def load_wikidata_stations(area: Any, modes: Iterable[str] = MODES, client: Optional[SparqlClient] = None, cache_dir: Optional[Union[str, Path]] = None,
                           languages: str = "mul,en") -> gpd.GeoDataFrame:
    """The stations of an area.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        modes: Any of ``rail``, ``metro``, ``tram``, ``bus``.
        client: Anything with ``query(sparql) -> list[dict]``; None = a `SparqlClient`.
        cache_dir: Cache of that client.
        languages: Languages of the names, the preferred first.

    Returns:
        The station table (`pygeofeatures.transport.stations`); ``source_id`` is the Wikidata item.
    """
    client = client or SparqlClient(cache_dir)
    rows = []
    for mode in modes:
        items: dict[str, dict] = {}
        for row in (row for box in _boxes(bounds(area)) for row in client.query(_query(mode, box, languages))):
            item = items.setdefault(row["item"].rsplit("/", 1)[-1], {"name": row.get("itemLabel"), "coord": row["coord"], "dates": {}, "rebuilt": set(), "works": False})
            item["works"] |= bool(row.get("works"))
            date = _partial_date(row.get("time"), row.get("precision"))
            if date:
                if row.get("rebuild") and row["prop"] in _OPENING:
                    item["rebuilt"].add(date)
                else:
                    item["dates"].setdefault(row["prop"], []).append(date)
        rows += [_station(qid, mode, item) for qid, item in items.items()]
    return station_table(rows, area)


def _boxes(box: tuple) -> list[tuple]:
    """The box in parts of at most `_BOX_DEG`."""
    west, south, east, north = box
    x, y = (np.linspace(a, b, max(1, math.ceil((b - a) / _BOX_DEG)) + 1).tolist() for a, b in ((west, east), (south, north)))
    return [(x[i], y[j], x[i + 1], y[j + 1]) for i in range(len(x) - 1) for j in range(len(y) - 1)]


def _query(mode: str, box: tuple, languages: str) -> str:
    """SPARQL of one mode in a box."""
    west, south, east, north = (round(v, 5) for v in box)
    classes = " ".join(f"wd:{c}" for c in CLASSES[mode])
    minus = "".join(f" MINUS {{ ?class wdt:P279* wd:{c} }}" for c in _NOT_RAIL) if mode == "rail" else ""
    properties = " ".join(f'("{p}" p:{p} psv:{p})' for p in _PROPERTIES)
    roles = " ".join(f"wd:{r}" for r in _REBUILD)
    return f"""SELECT DISTINCT ?item ?itemLabel ?coord ?prop ?time ?precision ?rebuild ?works WHERE {{
  SERVICE wikibase:box {{ ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerWest "Point({west} {south})"^^geo:wktLiteral ; wikibase:cornerEast "Point({east} {north})"^^geo:wktLiteral . }}
  ?item wdt:P31 ?class . VALUES ?root {{ {classes} }} ?class wdt:P279* ?root .{minus}
  OPTIONAL {{ VALUES (?prop ?claim ?value) {{ {properties} }}
    ?item ?claim ?statement . ?statement wikibase:rank ?rank ; ?value [ wikibase:timeValue ?time ; wikibase:timePrecision ?precision ] .
    FILTER(?rank != wikibase:DeprecatedRank)
    BIND(IF(EXISTS {{ VALUES ?q {{ pq:P3831 pq:P793 pq:P1013 }} VALUES ?role {{ {roles} }} ?statement ?q ?role }}, 1, ?none) AS ?rebuild) }}
  OPTIONAL {{ ?item p:P5817/ps:P5817 wd:{_UNDER_WORKS} . BIND(1 AS ?works) }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{languages}" . }}
}}"""


def _partial_date(time: Optional[str], precision: Optional[str]) -> Optional[str]:
    """A Wikidata time at its precision (9 year, 10 month, 11 day); coarser or unknown values give None."""
    length = {9: 4, 10: 7, 11: 10}.get(min(int(precision or 0), 11))
    return time[:length] if length and time and time[:4].isdigit() else None


def _station(qid: str, mode: str, item: dict) -> dict:
    """One row from the dates of an item."""
    dates, rebuilt = item["dates"], set(item["rebuilt"])
    openings = sorted((value, prop) for prop in ("P1619", "P729") for value in dates.get(prop, []))
    openings = openings or sorted((value, "P571") for value in dates.get("P571", []))
    closed = next((p for p in ("P3999", "P576") if p in dates), None)
    end = max(dates[closed]) if closed else None
    if end and openings and openings[-1][0] > end:
        end = None
    if item["works"] and len({value[:4] for value, _ in openings}) == 1:
        rebuilt |= {value for value, _ in openings}
        openings = []
    best = earliest([value for value, _ in openings], list(rebuilt))
    start, opened = openings[best] if best is not None else (None, None)
    used = opened or (closed if end else None)
    lon, lat = (float(v) for v in item["coord"].partition("(")[2].rstrip(")").split())
    name = item["name"] if item["name"] != qid else None
    return {"name": name, "mode": mode, "start_date": start, "end_date": end, "bound": "exact" if start else None,
            "source": f"wikidata:{used}" if used else "wikidata", "source_id": qid, "disused": False, "rebuilt": min(rebuilt, default=None) if start is None else None, "geometry": shapely.Point(lon, lat)}
