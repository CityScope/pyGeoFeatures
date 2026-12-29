"""Unbuildable land from an OpenStreetMap extract (read with pyosmium, never Overpass).

Kinds (a polygon can have one): ``park`` (public parks, commons, village greens, recreation grounds; not private gardens), ``water`` (lakes, reservoirs, river banks),
``protected`` (protected areas, nature reserves and national parks; biosphere reserves protect nothing by themselves and are left out), ``forest`` (forest and woodland) and ``sea`` (from the coastline, :func:`sea`).
Farmland is buildable and not listed.
"""
from __future__ import annotations

import re
from typing import Optional, Sequence

import geopandas as gpd
import numpy as np
import pandas as pd

KINDS = ("park", "water", "protected", "forest", "sea")
SEA_TILE = 0.1      # degrees: the coastline is closed into land and sea one tile at a time
_KEYS = ("leisure", "landuse", "natural", "boundary", "waterway", "access")
_BIOSPHERE = re.compile("biosph|biosf|biosfär", re.I)


def _kind(tags) -> Optional[str]:
    """The kind of an area from its tags, or None when it is not unbuildable land."""
    g = tags.get
    if g("access") in ("private", "no"):
        return None
    if g("natural") == "water" or g("landuse") in ("reservoir", "basin") or g("waterway") == "riverbank":
        return "water"
    if g("boundary") in ("protected_area", "national_park") or g("leisure") == "nature_reserve":
        return None if _BIOSPHERE.search(" ".join(g(k) or "" for k in ("protection_title", "designation", "name"))) else "protected"
    if g("leisure") in ("park", "common", "recreation_ground") or g("landuse") in ("recreation_ground", "village_green"):
        return "park"
    if g("landuse") == "forest" or g("natural") == "wood":
        return "forest"
    return None


def load(pbf: str, bbox: Optional[Sequence[float]] = None) -> gpd.GeoDataFrame:
    """The unbuildable areas of an extract (``bbox`` = west, south, east, north in degrees keeps only those that reach it), EPSG:4326, with ``kind``."""
    import osmium
    import shapely.wkb as wkb
    from shapely.geometry import box

    wf = osmium.geom.WKBFactory()
    window = box(*bbox) if bbox is not None else None
    rows = []
    fp = osmium.FileProcessor(str(pbf)).with_areas().with_filter(osmium.filter.KeyFilter(*_KEYS))
    for o in fp:
        if not o.is_area():
            continue
        k = _kind(o.tags)
        if k is None:
            continue
        try:
            geom = wkb.loads(wf.create_multipolygon(o), hex=True)
        except Exception:  # noqa: BLE001 - a broken OSM area
            continue
        if window is not None and not geom.intersects(window):
            continue
        rows.append((k, geom))
    return gpd.GeoDataFrame(rows, columns=["kind", "geometry"], crs=4326)


def coastline(pbf: str) -> gpd.GeoSeries:
    """The coastline of an extract, EPSG:4326 (OSM draws it with the land on the left and the sea on the right)."""
    import osmium
    import shapely.wkb as wkb

    wf = osmium.geom.WKBFactory()
    lines = []
    for o in osmium.FileProcessor(str(pbf)).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.TagFilter(("natural", "coastline"))):
        try:
            lines.append(wkb.loads(wf.create_linestring(o), hex=True))
        except Exception:  # noqa: BLE001 - a way cut at the border of the extract
            continue
    return gpd.GeoSeries(lines, crs=4326)


def sea(coast: gpd.GeoSeries, tile: float = SEA_TILE) -> gpd.GeoDataFrame:
    """The sea next to a coastline: in every tile the coast crosses, the pieces that lie to its right (``kind`` = ``sea``, EPSG:4326). Tiles without coast are not returned."""
    import shapely
    from shapely.geometry import box

    out = []
    if len(coast):
        tree, b = coast.sindex, coast.bounds
        ij = {(i, j) for x0, y0, x1, y1 in b.to_numpy() for i in range(int(np.floor(x0 / tile)), int(np.floor(x1 / tile)) + 1) for j in range(int(np.floor(y0 / tile)), int(np.floor(y1 / tile)) + 1)}
        for i, j in sorted(ij):
            t = box(i * tile, j * tile, (i + 1) * tile, (j + 1) * tile)
            lines = shapely.intersection(coast.values[tree.query(t, predicate="intersects")], t)
            parts = shapely.get_parts(lines)
            parts = parts[(shapely.get_type_id(parts) == 1) & (shapely.length(parts) > 0)]
            if not len(parts):
                continue
            pieces = shapely.get_parts(shapely.polygonize([*shapely.get_parts(shapely.union_all([*parts, t.boundary]))]))
            p, k = shapely.get_coordinates(parts, return_index=True)
            same = k[1:] == k[:-1]
            d, mid = (p[1:] - p[:-1])[same], ((p[1:] + p[:-1]) / 2)[same]
            length = np.hypot(*d.T)
            right = np.c_[d[:, 1], -d[:, 0]] / np.maximum(length, 1e-12)[:, None] * 1e-6      # a tenth of a metre off the middle of every segment
            r, l = shapely.points(mid + right), shapely.points(mid - right)
            st = shapely.STRtree(pieces)
            vote = np.zeros((2, len(pieces)))
            for side, pts in enumerate((r, l)):
                a, c = st.query(pts, predicate="within")
                np.add.at(vote[side], c, length[a])
            mixed = vote.min(0) > 0.05 * vote.sum(0)      # the coast ends inside the tile, at the border of the extract
            out += list(pieces[(vote[0] > vote[1]) & ~mixed]) + [_nearest_side(g, shapely.linestrings(np.stack([p[:-1][same], p[1:][same]], 1)), p[:-1][same], d, tile / 100) for g in pieces[mixed]]
    return gpd.GeoDataFrame({"kind": ["sea"] * len(out)}, geometry=out, crs=4326)


def _nearest_side(piece, segments, start: np.ndarray, d: np.ndarray, step: float):
    """The part of a piece whose nearest stretch of coast has it on its right: squares of ``step`` degrees judged by their middle."""
    import shapely

    x0, y0, x1, y1 = piece.bounds
    x, y = (v.ravel() for v in np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step)))
    near = shapely.STRtree(segments).nearest(shapely.points(x, y))
    right = d[near, 0] * (y - start[near, 1]) - d[near, 1] * (x - start[near, 0]) < 0
    h = step / 2
    return shapely.intersection(piece, shapely.union_all(shapely.box(x[right] - h, y[right] - h, x[right] + h, y[right] + h)))


def _hexagon_points(cells: Sequence[str], fwd, n: int = 4) -> np.ndarray:
    """Evenly spread points of every cell (the centres of the ``n * n`` triangles in each of its six wedges), shape (cells, points, 2), in the projection of ``fwd``."""
    import h3

    ring = np.array([[(lng, lat) for lat, lng in (lambda b: b if len(b) == 6 else (*b, b[-1], b[-1])[:6])(h3.cell_to_boundary(c)[:6])] for c in cells])
    x, y = fwd(ring[..., 0].ravel(), ring[..., 1].ravel())
    v = np.stack([x, y], -1).reshape(len(cells), 6, 2)
    c = v.mean(1, keepdims=True)
    w = [((i + 1 / 3) / n, (j + 1 / 3) / n) for i in range(n) for j in range(n - i)] + [((i + 2 / 3) / n, (j + 2 / 3) / n) for i in range(n - 1) for j in range(n - 1 - i)]
    a, b = np.array(w).T
    d1, d2 = v - c, np.roll(v, -1, axis=1) - c
    return (c[:, :, None] + a[None, None, :, None] * d1[:, :, None] + b[None, None, :, None] * d2[:, :, None]).reshape(len(cells), -1, 2)


def cell_shares(areas: gpd.GeoDataFrame, cells: Sequence[str]) -> pd.DataFrame:
    """The share (0 to 1) of every H3 cell's area covered by each kind and by any of them (``unbuildable_share``): ``h3_cell``, a ``<kind>_share`` per :data:`KINDS`, ``unbuildable_share``.

    The areas are drawn on a grid about a tenth of a cell's edge wide, tile by tile, and read at 96 points of every cell (within about 0.01 of the exact share), so a whole country takes minutes."""
    import h3
    import shapely
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    cells = [str(c) for c in cells]
    out = pd.DataFrame({"h3_cell": cells})
    if areas.empty or not cells:
        for k in (*KINDS, "unbuildable"):
            out[k + "_share"] = 0.0
        return out
    lat, lng = np.array([h3.cell_to_latlng(c) for c in cells[:: max(1, len(cells) // 500)]]).mean(0)
    utm = gpd.GeoSeries(gpd.points_from_xy([lng], [lat]), crs=4326).estimate_utm_crs()
    pts = _hexagon_points(cells, Transformer.from_crs(4326, utm, always_xy=True).transform)
    n = pts.shape[1]
    px = max(2.0, h3.average_hexagon_edge_length(h3.get_resolution(cells[0]), unit="m") / 10)
    size = 2048
    xy = pts.reshape(-1, 2)
    origin = np.floor(xy.min(0) / px) * px
    ij = np.floor((xy - origin) / px).astype(np.int64)
    tile = (ij[:, 0] // size) * 1_000_000 + ij[:, 1] // size
    order = np.argsort(tile, kind="stable")
    cut = np.flatnonzero(np.diff(tile[order])) + 1
    a = areas[["kind", "geometry"]].to_crs(utm)
    geom, kind = shapely.make_valid(a.geometry.values), a["kind"].to_numpy()
    tree = shapely.STRtree(geom)
    bits = np.zeros(len(xy), np.uint8)
    for idx in np.split(order, cut):
        tx, ty = ij[idx[0]] // size
        x0, y0 = origin + np.array([tx, ty]) * size * px
        x1, y1 = x0 + size * px, y0 + size * px
        hit = tree.query(shapely.box(x0, y0, x1, y1))
        if not len(hit):
            continue
        part = shapely.clip_by_rect(geom[hit], x0 - px, y0 - px, x1 + px, y1 + px)
        full = ~shapely.is_empty(part) & (shapely.get_dimensions(part) == 2)
        part, k = part[full], kind[hit][full]
        c, r = ij[idx, 0] - tx * size, size - 1 - (ij[idx, 1] - ty * size)
        for b, name in enumerate(KINDS):
            if (k == name).any():
                grid = rasterize(part[k == name], out_shape=(size, size), transform=from_origin(x0, y1, px, px), default_value=1, dtype="uint8")
                bits[idx] |= grid[r, c] << b
    bits = bits.reshape(-1, n)
    for b, name in enumerate(KINDS):
        out[name + "_share"] = ((bits >> b) & 1).mean(1)
    out["unbuildable_share"] = (bits > 0).mean(1)
    return out
