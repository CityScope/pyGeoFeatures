"""The tracks that services between stops run on: each pair of consecutive stops is joined by the shortest way along the tracks of OpenStreetMap, so no route shapes are needed.

    from pygeofeatures.transport.railways.worldwide.osm import load_railways, services_on_tracks
    used = services_on_tracks(load_railways(pbf, aoi, service_tracks=True), pairs, to_metric)
    used.tracks       # stretches of track with ``alignment``, ``length_m`` and ``services``, the number of services that run on them

A stop may use any track within ``STOP_REACH_M``. Feeds and OpenStreetMap place the same station up to a few hundred metres apart.
"""
from __future__ import annotations
from typing import Any

from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np
import polars as pl
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

STOP_REACH_M = 300.0      # from a stop to a track it uses
STEP_M = 50.0             # longest stretch of track
STOP_WEIGHT = 3.0         # a metre from the stop to the track counts as so many along the track: the nearest track wins unless it leads elsewhere
SERVICE_WEIGHT = 2.0      # the same for crossovers and sidings: used to change track, not to run on
MAX_DETOUR, SLACK_M = 2.0, 1000.0      # a way longer than this many times the straight line plus the slack is not the way of the service


@dataclass
class TrackUse:
    """``tracks``: ``x, y`` (middle, metric), ``length_m, alignment, kind, services`` and the ends ``x0, y0, x1, y1`` of the stretches in use. ``calls``: ``x, y, alignment, services``: the alignment of the track at both ends of every pair.
    ``found``: which pairs have a way along the tracks."""

    tracks: pl.DataFrame
    calls: pl.DataFrame
    found: np.ndarray


def _graph(railways: pl.DataFrame, to_metric, kind_weight: Dict[str, float]):
    """Vertices and stretches of the tracks: ways that share a node are joined there, ways that only cross are not."""
    lines = shapely.transform(shapely.from_wkb(railways["geometry"].to_numpy()), lambda c: np.column_stack(to_metric.transform(c[:, 0], c[:, 1])))
    xy, way = shapely.get_coordinates(shapely.segmentize(lines, STEP_M), return_index=True)
    _, node = np.unique(np.round(xy, 2), axis=0, return_inverse=True)
    node = node.ravel()
    at = np.zeros((node.max() + 1, 2))
    at[node] = xy
    i = np.flatnonzero((way[1:] == way[:-1]) & (node[1:] != node[:-1]))
    a, b, w = node[i], node[i + 1], way[i]
    length = np.hypot(*(xy[i + 1] - xy[i]).T)
    kind = railways["kind"].to_numpy()
    factor = np.array([kind_weight.get(k, 1.0) for k in kind], float)
    if "service" in railways.columns:
        factor = factor * np.where(railways["service"].is_not_null().to_numpy(), SERVICE_WEIGHT, 1.0)
    return at, a, b, w, length, length * factor[w]


def services_on_tracks(railways: pl.DataFrame, pairs: pl.DataFrame, to_metric: Any, kind_weight: Optional[Dict[str, float]] = None) -> TrackUse:
    """Puts services on the tracks.

    Args:
        railways: Tracks (``loader.load_railways``, best with ``service_tracks=True``: services change track over the crossovers).
        pairs: ``x0, y0, x1, y1`` (metric positions of two consecutive stops) and ``services`` (how many run between them).
        to_metric: Transformer from EPSG:4326 to the metric CRS of ``pairs``.
        kind_weight: ``{railway kind: factor on its length}``: above 1 for the kinds a service seldom runs on.
    """
    empty = TrackUse(pl.DataFrame(schema={"x": pl.Float64, "y": pl.Float64, "length_m": pl.Float64, "alignment": pl.Utf8, "kind": pl.Utf8, "services": pl.Float64, "x0": pl.Float64, "y0": pl.Float64, "x1": pl.Float64, "y1": pl.Float64}),
                     pl.DataFrame(schema={"x": pl.Float64, "y": pl.Float64, "alignment": pl.Utf8, "services": pl.Float64}), np.zeros(len(pairs), bool))
    if not len(railways) or not len(pairs):
        return empty
    at, a, b, way, length, cost = _graph(railways, to_metric, kind_weight or {})
    ends = np.vstack([pairs.select("x0", "y0").to_numpy(), pairs.select("x1", "y1").to_numpy()])
    stops, stop_of = np.unique(np.round(ends, 0), axis=0, return_inverse=True)
    start, end = stop_of.ravel().reshape(2, -1)
    # every stop is two vertices, one only to leave from and one only to arrive at, so that no way leads through a stop
    n, m = len(at), len(stops)
    near = cKDTree(at).query_ball_point(stops, STOP_REACH_M)
    s = np.repeat(np.arange(m), [len(x) for x in near])
    t = np.concatenate([np.asarray(x, int) for x in near]) if len(s) else np.zeros(0, int)
    walk = STOP_WEIGHT * np.hypot(*(at[t] - stops[s]).T) + 0.01
    order = np.lexsort((cost, np.maximum(a, b), np.minimum(a, b)))     # the shorter of two stretches between the same vertices
    lo, hi = np.minimum(a, b)[order], np.maximum(a, b)[order]
    first = np.r_[True, (lo[1:] != lo[:-1]) | (hi[1:] != hi[:-1])]
    edge, lo, hi = order[first], lo[first], hi[first]
    graph = csr_matrix((np.r_[cost[edge], cost[edge], walk, walk], (np.r_[lo, hi, n + s, t], np.r_[hi, lo, t, n + m + s])), shape=(n + 2 * m, n + 2 * m))
    key = lo.astype(np.int64) * n + hi     # sorted: finds the stretch between two vertices
    straight = np.hypot(*(stops[start] - stops[end]).T)
    services, found, calls = pairs["services"].to_numpy().astype(float), np.zeros(len(pairs), bool), []
    use, alignment = np.zeros(len(edge)), railways["alignment"].to_numpy()
    for o in np.unique(start):
        k = np.flatnonzero((start == o) & (end != o))
        if not len(k):
            continue
        limit = MAX_DETOUR * straight[k] + SLACK_M + 2 * STOP_WEIGHT * STOP_REACH_M
        dist, prev = dijkstra(graph, indices=n + o, limit=2 * limit.max(), return_predecessors=True)
        for j, longest in zip(k, limit):
            v, path = n + m + end[j], []
            if not np.isfinite(dist[v]):
                continue
            v = prev[v]
            while v < n:
                path.append(v)
                v = prev[v]
            p = np.array(path)
            if len(p) < 2:
                continue
            e = np.searchsorted(key, np.minimum(p[1:], p[:-1]).astype(np.int64) * n + np.maximum(p[1:], p[:-1]))
            if length[edge[e]].sum() > longest:
                continue
            use[e] += services[j]
            found[j] = True
            calls += [(*stops[end[j]], alignment[way[edge[e[0]]]], services[j]), (*stops[o], alignment[way[edge[e[-1]]]], services[j])]
    if not found.any():
        return empty
    on = np.flatnonzero(use > 0)
    g, mid = edge[on], (at[lo[on]] + at[hi[on]]) / 2
    kind = railways["kind"].to_numpy()
    tracks = pl.DataFrame({"x": mid[:, 0], "y": mid[:, 1], "length_m": length[g], "alignment": alignment[way[g]].tolist(), "kind": kind[way[g]].tolist(), "services": use[on],
                           "x0": at[lo[on], 0], "y0": at[lo[on], 1], "x1": at[hi[on], 0], "y1": at[hi[on], 1]}, schema=empty.tracks.schema)
    return TrackUse(tracks, pl.DataFrame(calls, schema=empty.calls.schema, orient="row"), found)
