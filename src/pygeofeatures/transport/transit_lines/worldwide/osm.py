"""Public transport lines and stops of ``.osm.pbf`` extracts, read with pyosmium (the ``osm`` extra), never Overpass.

`load_bus_lines` gives the bus stops and which lines call at them. `OsmData` gives the route relations, stations, bus stops and places of a box:

    from pygeofeatures.osm import fetch_extract
    pbf = fetch_extract("europe/andorra-latest.osm.pbf", "andorra.osm.pbf")   # skipped when the file exists
    osm = OsmData(pbf, bbox=(south, west, north, east), cache="cache/osm/coverage_check")
    osm.routes        # id, route, ref, name, operator, network, interval, opening_hours, from_, to, minx, miny, maxx, maxy
    osm.stations      # railway=station/halt/tram_stop, public_transport=station+train: osm_id, name, railway, station, network, lat, lon
    osm.bus_stops     # lat, lon (highway=bus_stop or public_transport=platform+bus=yes)
    osm.places        # place=city/town/suburb/district with a name: name, place, lat, lon

A relation is kept when at least one member lies inside the box. The result is cached under ``cache``, keyed by file size, time and box. The GDAL OSM driver is not used: it drops most route relations.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import tempfile
from pathlib import Path
from typing import Iterable, Sequence, Tuple, Union

import numpy as np
import pandas as pd

ROUTE_TYPES = ("bus", "trolleybus", "tram", "subway", "light_rail", "train", "monorail", "ferry", "share_taxi")
#: ``route`` values of a line of buses
BUS_ROUTES = ("bus", "trolleybus")


def load_bus_lines(extracts: Union[str, Iterable]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """``(stops [id, lat, lon], calls [line, stop])`` of the extracts; an object that several of them hold counts once.

    Stops are ``highway=bus_stop`` and platforms for buses; a line is a relation ``type=route`` and its stops those of its members that are stops.

    Args:
        extracts: ``.osm.pbf`` file, or several.
    """
    import osmium

    stops, calls = {}, set()
    for f in [extracts] if isinstance(extracts, (str, os.PathLike)) else extracts:
        for o in osmium.FileProcessor(str(f), osmium.osm.NODE | osmium.osm.RELATION).with_filter(osmium.filter.KeyFilter("highway", "public_transport", "route")):
            t = o.tags
            if o.is_node():
                if t.get("highway") == "bus_stop" or (t.get("public_transport") == "platform" and t.get("bus") == "yes"):
                    stops[o.id] = (o.location.lat, o.location.lon)
            elif t.get("type") == "route" and t.get("route") in BUS_ROUTES:
                calls.update((o.id, m.ref) for m in o.members if m.type == "n")
    s = pd.DataFrame([(i, *x) for i, x in stops.items()], columns=["id", "lat", "lon"])
    c = pd.DataFrame(sorted(calls), columns=["line", "stop"])
    return s, c[c["stop"].isin(stops)].reset_index(drop=True)


class OsmData:
    """Public-transport objects of a PBF extract inside `bbox` = (south, west, north, east). See the module docstring."""

    def __init__(self, pbf: str | os.PathLike, bbox: Sequence[float], cache: str | os.PathLike | None = None) -> None:
        """Open a Geofabrik ``.pbf`` extract and restrict reads to ``bbox``."""
        self.pbf, self.bbox = Path(pbf), tuple(float(x) for x in bbox)
        if not self.pbf.is_file():
            raise FileNotFoundError(f"OSM extract not found: {self.pbf} (pygeofeatures.osm.fetch_extract downloads Geofabrik files)")
        st = self.pbf.stat()
        key = hashlib.md5(f"{self.pbf.resolve()}|{st.st_size}|{st.st_mtime_ns}|{self.bbox}".encode()).hexdigest()
        cfile = Path(cache) / f"osm_{key}.pkl" if cache else None
        if cfile and cfile.is_file():
            self.routes, self.stations, self.bus_stops, self.places = pickle.loads(cfile.read_bytes())
            return
        self.routes, self.stations, self.bus_stops, self.places = self._read()
        if cfile:
            cfile.parent.mkdir(parents=True, exist_ok=True)
            cfile.write_bytes(pickle.dumps((self.routes, self.stations, self.bus_stops, self.places)))

    # -- readers ------------------------------------------------------------------------------------------------------
    def _read(self):
        import osmium

        s, w, n, e = self.bbox
        inside = lambda lat, lon: s <= lat <= n and w <= lon <= e  # noqa: E731
        # pass 1: route relations (all of them; filtered by position after pass 2)
        rels = []
        want_nodes, want_ways = set(), set()
        for o in osmium.FileProcessor(str(self.pbf), osmium.osm.RELATION):
            if o.tags.get("type") == "route" and o.tags.get("route") in ROUTE_TYPES:
                nodes = [m.ref for m in o.members if m.type == "n"]
                ways = [m.ref for m in o.members if m.type == "w"]
                rels.append((o.id, {k: o.tags.get(k, "") for k in ("route", "ref", "name", "operator", "network", "interval", "opening_hours", "from", "to")}, nodes, ways))
                want_nodes.update(nodes)
                want_ways.update(ways[:3])  # a few ways are enough to place a relation that has no stop nodes
        # pass 2: coordinates + stations / bus stops / places
        coord, wcoord, st, bus, pl = {}, {}, [], [], []
        idx = tempfile.mktemp(suffix=".nodes", dir=tempfile.gettempdir())
        try:
            fp = osmium.FileProcessor(str(self.pbf), osmium.osm.NODE | osmium.osm.WAY).with_locations("sparse_file_array," + idx)
            for o in fp:
                if o.is_node():
                    if not o.location.valid():
                        continue
                    lat, lon = o.location.lat, o.location.lon
                    if o.id in want_nodes:
                        coord[o.id] = (lat, lon)
                    t = o.tags
                    if not len(t) or not inside(lat, lon):
                        continue
                    if t.get("railway") in ("station", "halt", "tram_stop") or (t.get("public_transport") == "station" and t.get("train") == "yes"):
                        st.append(dict(osm_id=o.id, name=t.get("name", ""), railway=t.get("railway", ""), station=t.get("station", ""), network=t.get("network", ""), lat=lat, lon=lon))
                    elif t.get("highway") == "bus_stop" or (t.get("public_transport") == "platform" and t.get("bus") == "yes"):
                        bus.append((lat, lon))
                    if t.get("place") in ("city", "town", "suburb", "district") and t.get("name"):
                        pl.append(dict(name=t["name"], place=t["place"], lat=lat, lon=lon))
                elif o.id in want_ways:
                    for nd in o.nodes:
                        if nd.location.valid():
                            wcoord[o.id] = (nd.location.lat, nd.location.lon)
                            break
        finally:
            Path(idx).unlink(missing_ok=True)
        rows = []
        for rid, tg, nodes, ways in rels:
            pts = [coord[x] for x in nodes if x in coord] or [wcoord[x] for x in ways[:3] if x in wcoord]
            if not any(inside(la, lo) for la, lo in pts):
                continue
            la, lo = zip(*pts)
            rows.append(dict(id=rid, route=tg["route"], ref=tg["ref"], name=tg["name"], operator=tg["operator"], network=tg["network"], interval=tg["interval"],
                             opening_hours=tg["opening_hours"], from_=tg["from"], to=tg["to"], minx=min(lo), miny=min(la), maxx=max(lo), maxy=max(la)))
        routes = pd.DataFrame(rows, columns=["id", "route", "ref", "name", "operator", "network", "interval", "opening_hours", "from_", "to", "minx", "miny", "maxx", "maxy"])
        return (routes, pd.DataFrame(st, columns=["osm_id", "name", "railway", "station", "network", "lat", "lon"]),
                np.array(bus, dtype=float).reshape(-1, 2), pd.DataFrame(pl, columns=["name", "place", "lat", "lon"]))

    # -- queries inside a cluster bbox -------------------------------------------------------------------------------
    def inside(self, bbox: Sequence[float]) -> dict:
        """Counts / names of OSM objects inside `bbox` = (south, west, north, east): bus stops, stations, places.

        Args:
            bbox: ``(south, west, north, east)``.

        Returns:
            ``osm_bus_stops``, ``osm_stations``, ``osm_route_relations``, ``osm_route_refs`` and ``places``.
        """
        s, w, n, e = bbox
        bs = self.bus_stops
        nb = int(((bs[:, 0] >= s) & (bs[:, 0] <= n) & (bs[:, 1] >= w) & (bs[:, 1] <= e)).sum()) if len(bs) else 0
        stn = self.stations[(self.stations.lat >= s) & (self.stations.lat <= n) & (self.stations.lon >= w) & (self.stations.lon <= e)]
        pl = self.places[(self.places.lat >= s) & (self.places.lat <= n) & (self.places.lon >= w) & (self.places.lon <= e)]
        r = self.routes
        rin = r[(r.maxy >= s) & (r.miny <= n) & (r.maxx >= w) & (r.minx <= e)]
        return dict(osm_bus_stops=nb, osm_stations=list(stn.name.replace("", np.nan).dropna())[:10], osm_route_relations=int(len(rin)),
                    osm_route_refs=sorted({x for x in rin.ref if x})[:25], places=list(pl.name)[:6])
