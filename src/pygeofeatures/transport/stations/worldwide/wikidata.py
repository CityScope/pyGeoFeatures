"""Stations of an area from Wikidata.

Opening: P1619, else P571 (inception). Closing: P3999, else P576. Of several openings the first counts; a closing followed by a new opening is ignored.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Optional, Union

import geopandas as gpd
import shapely

from ....clients import SparqlClient
from ....osm.areas import bounds
from ..table import MODES, station_table

#: classes of each mode; subclasses count
CLASSES = {"rail": ("Q55488", "Q55678"), "metro": ("Q928830",), "tram": ("Q2175765",), "bus": ("Q953806", "Q494829")}
#: a class under these is not ``rail``, although it is a subclass of railway station
_NOT_RAIL = ("Q928830", "Q2175765")
_PROPERTIES = ("P1619", "P571", "P3999", "P576")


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
        for row in client.query(_query(mode, bounds(area), languages)):
            item = items.setdefault(row["item"].rsplit("/", 1)[-1], {"name": row.get("itemLabel"), "coord": row["coord"], "dates": {}})
            date = _partial_date(row.get("time"), row.get("precision"))
            if date:
                item["dates"].setdefault(row["prop"], []).append(date)
        rows += [_station(qid, mode, item) for qid, item in items.items()]
    return station_table(rows, area)


def _query(mode: str, box: tuple, languages: str) -> str:
    """SPARQL of one mode in a box."""
    west, south, east, north = (round(v, 5) for v in box)
    classes = " ".join(f"wd:{c}" for c in CLASSES[mode])
    minus = "".join(f" MINUS {{ ?class wdt:P279* wd:{c} }}" for c in _NOT_RAIL) if mode == "rail" else ""
    properties = " ".join(f'("{p}" p:{p} psv:{p})' for p in _PROPERTIES)
    return f"""SELECT DISTINCT ?item ?itemLabel ?coord ?prop ?time ?precision WHERE {{
  SERVICE wikibase:box {{ ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerWest "Point({west} {south})"^^geo:wktLiteral ; wikibase:cornerEast "Point({east} {north})"^^geo:wktLiteral . }}
  ?item wdt:P31 ?class . VALUES ?root {{ {classes} }} ?class wdt:P279* ?root .{minus}
  OPTIONAL {{ VALUES (?prop ?claim ?value) {{ {properties} }}
    ?item ?claim ?statement . ?statement a wikibase:BestRank ; ?value [ wikibase:timeValue ?time ; wikibase:timePrecision ?precision ] . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{languages}" . }}
}}"""


def _partial_date(time: Optional[str], precision: Optional[str]) -> Optional[str]:
    """A Wikidata time at its precision (9 year, 10 month, 11 day); coarser or unknown values give None."""
    length = {9: 4, 10: 7, 11: 10}.get(min(int(precision or 0), 11))
    return time[:length] if length and time and time[:4].isdigit() else None


def _station(qid: str, mode: str, item: dict) -> dict:
    """One row from the dates of an item."""
    dates = item["dates"]
    opened = next((p for p in ("P1619", "P571") if p in dates), None)
    closed = next((p for p in ("P3999", "P576") if p in dates), None)
    start = min(dates[opened]) if opened else None
    end = max(dates[closed]) if closed else None
    if end and opened and max(dates[opened]) > end:
        end = None
    used = opened or (closed if end else None)
    lon, lat = (float(v) for v in item["coord"].partition("(")[2].rstrip(")").split())
    name = item["name"] if item["name"] != qid else None
    return {"name": name, "mode": mode, "start_date": start, "end_date": end, "bound": "exact" if start else None,
            "source": f"wikidata:{used}" if used else "wikidata", "source_id": qid, "disused": False, "geometry": shapely.Point(lon, lat)}
