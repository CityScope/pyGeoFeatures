"""Relations with their members in order, for route relations and others where order and role count."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Optional, Union

import polars as pl

from .areas import as_area, bounds
from .extracts import download_geofabrik
from .reader import Tags, duckdb_connection, tag_condition, way_points
from .source import choose_source

def load_relations(tags: Optional[Tags] = None, area: Any = None, pbf: Union[str, Path, None] = None, ids: Optional[Iterable[int]] = None, output_folder: Optional[str] = None) -> list:
    """Relations with their members in order, for route relations and others where the order and the role count.

    Args:
        tags: See `load_features`.
        area: See `load_features`. A relation is in the area when a member is in its bounding box.
        pbf: See `load_features`.
        output_folder: See `load_features`.
        ids: Read these relations instead of asking by tag.

    Returns:
        ``[{"id", "tags", "members": [{"type", "ref", "role", "tags", "lat", "lon" (nodes) or "geometry": [(lat, lon), ...] (ways)}]}]``. A member outside the extract has no position.
    """
    if pbf is None:
        pbf = choose_source(area, output_folder, overpass_max_km2=0).path or download_geofabrik(as_area(area), output_folder)
    path, box = str(pbf), bounds(area)
    if ids is None:
        where, params = tag_condition(tags)
    else:
        where, params = "list_contains(?, id)", [[int(i) for i in ids]]
    con = duckdb_connection()
    try:
        found = con.sql(f"SELECT id, map_entries(tags) AS tags, refs, ref_types::VARCHAR[] AS types, ref_roles AS roles FROM ST_ReadOSM(?) WHERE kind = 'relation' AND {where}", params=[path, *params]).pl().unique("id", keep="first", maintain_order=True)
        members = found.explode("refs", "types", "roles", empty_as_null=True)
        con.register("_members", members.select(pl.col("refs").alias("id"), pl.col("types").alias("type")).drop_nulls().unique())
        near = con.sql("SELECT kind::VARCHAR AS type, o.id, map_entries(o.tags) AS tags, o.refs, lon, lat FROM ST_ReadOSM(?) o JOIN _members m ON o.id = m.id AND o.kind::VARCHAR = m.type WHERE o.kind IN ('node', 'way')", params=[path]).pl()
        ways = near.filter(pl.col("type") == "way").select(pl.col("id").alias("way_id"), "refs")
        points = way_points(con, path, ways) if len(ways) else None
    finally:
        con.close()
    text = {(k, i): {e["key"]: e["value"] for e in t or []} for k, i, t in near.select("type", "id", "tags").iter_rows()}
    position = {i: (lat, lon) for k, i, lon, lat in near.select("type", "id", "lon", "lat").iter_rows() if k == "node"}
    line = {} if points is None else {i: list(zip(lat, lon)) for i, lat, lon in points.group_by("way_id", maintain_order=True).agg("lat", "lon").iter_rows()}
    out = []
    for i, t, refs, types, roles in found.iter_rows():
        members, inside = [], box is None
        for kind, ref, role in zip(types or [], refs or [], roles or []):
            m = {"type": kind, "ref": ref, "role": role or "", "tags": text.get((kind, ref), {})}
            here = []
            if kind == "node" and ref in position:
                m["lat"], m["lon"] = position[ref]
                here = [position[ref]]
            elif kind == "way" and ref in line:
                m["geometry"] = here = line[ref]
            inside = inside or any(box[0] <= x <= box[2] and box[1] <= y <= box[3] for y, x in here)
            members.append(m)
        if inside:
            out.append({"id": i, "tags": {e["key"]: e["value"] for e in t or []}, "members": members})
    return out
