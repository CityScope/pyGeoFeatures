"""Street-network metrics per H3 cell from an OpenStreetMap extract (read with pyosmium, never Overpass).

Per cell: ``street_length_m`` (length of streets and paths), ``street_nodes`` (junction and end points), ``street_intersections`` (nodes where three or more street ends meet),
``street_deadends`` (nodes where one street ends) and the derived ``street_connectivity`` (intersections / (intersections + dead ends), 1 = no cul-de-sacs).
Motorways and their ramps are left out (not part of the street grid people use).
"""
from __future__ import annotations

from typing import Optional, Sequence

import h3
import numpy as np
import pandas as pd

HIGHWAYS = ("residential", "living_street", "unclassified", "tertiary", "tertiary_link", "secondary", "secondary_link", "primary", "primary_link", "trunk", "trunk_link",
            "service", "pedestrian", "footway", "path", "cycleway", "steps", "track")
RES = 10


def load(pbf: str, bbox: Optional[Sequence[float]] = None, res: int = RES) -> pd.DataFrame:
    """Street metrics per H3 cell of ``res`` (``bbox`` = west, south, east, north keeps only ways that start inside it).

    Returns:
        Frame indexed by cell with the five columns above.
    """
    import osmium

    from array import array
    nid_a, end_a, lat_a, lon_a = array('q'), array('b'), array('d'), array('d')   # one entry per way node occurrence (compact arrays: a country has tens of millions)
    seg_cell, seg_len = array('Q'), array('f')
    fp = osmium.FileProcessor(str(pbf), osmium.osm.NODE | osmium.osm.WAY).with_locations()
    for w in fp:
        if not w.is_way():
            continue
        if w.tags.get("highway") not in HIGHWAYS:
            continue
        pts = [(n.ref, n.location.lat, n.location.lon) for n in w.nodes if n.location.valid()]
        if len(pts) < 2:
            continue
        if bbox is not None and not (bbox[0] <= pts[0][2] <= bbox[2] and bbox[1] <= pts[0][1] <= bbox[3]):
            continue
        for k, (nid, a, b) in enumerate(pts):
            nid_a.append(nid); end_a.append(1 if k in (0, len(pts) - 1) else 2); lat_a.append(a); lon_a.append(b)
        for (n0, a0, b0), (n1, a1, b1) in zip(pts[:-1], pts[1:]):
            dy, dx = (a1 - a0) * 111320.0, (b1 - b0) * 111320.0 * np.cos(np.radians((a0 + a1) / 2))
            seg_cell.append(h3.str_to_int(h3.latlng_to_cell((a0 + a1) / 2, (b0 + b1) / 2, res))); seg_len.append(float(np.hypot(dx, dy)))
    nid = np.frombuffer(nid_a, dtype=np.int64); ends = np.frombuffer(end_a, dtype=np.int8); lat = np.frombuffer(lat_a, dtype=np.float64); lon = np.frombuffer(lon_a, dtype=np.float64)
    deg = pd.Series(np.where(ends == 1, 1, 2), index=nid).groupby(level=0).sum()   # street ends meeting at a node: a way end counts 1, a way passing through counts 2
    first = pd.DataFrame({"lat": lat, "lon": lon}, index=nid)
    g = first[~first.index.duplicated()]
    g = g.assign(deg=deg.reindex(g.index).values)
    g["cell"] = [h3.str_to_int(h3.latlng_to_cell(a, b, res)) for a, b in zip(g.lat.values, g.lon.values)]
    nodes = g.groupby("cell").agg(street_nodes=("deg", "size"), street_intersections=("deg", lambda s: int((s >= 3).sum())), street_deadends=("deg", lambda s: int((s == 1).sum())))
    length = pd.Series(np.frombuffer(seg_len, dtype=np.float32).astype(float), index=np.frombuffer(seg_cell, dtype=np.uint64)).groupby(level=0).sum().rename("street_length_m")
    out = nodes.join(length, how="outer").fillna(0.0)
    out.index = [h3.int_to_str(int(c)) for c in out.index]
    out["street_connectivity"] = out.street_intersections / np.maximum(out.street_intersections + out.street_deadends, 1)
    return out


def to_cells(table: pd.DataFrame, cells: Sequence[str]) -> pd.DataFrame:
    """The street metrics of ``table`` (cells of ``RES``) on other H3 cells: counts and lengths are shared among the children of a coarser cell by area, so the sum over an area is unchanged
    (for finer target cells); ``street_connectivity`` is repeated."""
    res = h3.get_resolution(cells[0])
    if res < RES:
        raise ValueError("target cells must be as fine as the table's cells or finer")
    par = pd.Index([h3.cell_to_parent(c, RES) for c in cells])
    n = pd.Series(1.0, index=par).groupby(level=0).sum()   # target cells per table cell: children present, an even split
    t = table.reindex(par)
    out = pd.DataFrame(index=list(cells))
    for c in ("street_length_m", "street_nodes", "street_intersections", "street_deadends"):
        out[c] = (t[c].to_numpy() / n.reindex(par).to_numpy())
    out["street_connectivity"] = t["street_connectivity"].to_numpy()
    return out.fillna(0.0)
