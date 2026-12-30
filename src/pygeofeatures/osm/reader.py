"""Reads ``.osm.pbf`` files with DuckDB. Needs ``duckdb``.

File format: https://wiki.openstreetmap.org/wiki/PBF_Format. Areas: https://wiki.openstreetmap.org/wiki/Relation:multipolygon
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

import polars as pl
import shapely

from .areas import bounds
from .geometry import relation_geometry, way_area, way_lines
from .geometry_table import features_table

Tags = Union[Mapping, Sequence[Mapping]]
ELEMENTS = ("node", "way", "relation")
#: with more matching ways than this in the file, only those near the area are read (one more pass over the nodes)
MANY_WAYS = 50_000
NEAR_DEG = 0.05


def duckdb_connection() -> Any:
    """A DuckDB connection that can read ``.osm.pbf`` files (its spatial extension is downloaded once)."""
    import duckdb

    con = duckdb.connect()
    try:
        con.execute("LOAD spatial")
    except duckdb.Error:
        con.execute("INSTALL spatial; LOAD spatial")
    return con


def tag_condition(tags: Tags) -> tuple:
    """SQL for "has these tags" and its parameters. Within a mapping all the tags must be there, a list of mappings asks for any of them."""
    any_of, params = [], []
    for group in [tags] if isinstance(tags, Mapping) else tags:
        all_of = []
        for key, value in group.items():
            if value is None or value is True or value == "*":
                all_of.append("tags[?] IS NOT NULL")
                params.append(key)
            else:
                all_of.append("list_contains(?, tags[?])")
                params += [[value] if isinstance(value, str) else list(value), key]
        any_of.append("(" + " AND ".join(all_of) + ")")
    if not any_of:
        raise ValueError("no tags given")
    return "(" + " OR ".join(any_of) + ")", params


def node_positions(con, path: str, ids: pl.Series) -> pl.DataFrame:
    con.register("_wanted_nodes", pl.DataFrame({"node_id": ids}).unique())
    return con.sql("SELECT id AS node_id, lon, lat FROM ST_ReadOSM(?) WHERE kind = 'node' AND id IN (SELECT node_id FROM _wanted_nodes)", params=[path]).pl()


def way_points(con, path: str, ways: pl.DataFrame) -> pl.DataFrame:
    """``way_id, node_id, lon, lat`` of ``ways`` (``way_id, refs``), in the order of each way. A node outside a clipped extract is not in the file."""
    points = ways.select("way_id", "refs").explode("refs", empty_as_null=True).rename({"refs": "node_id"}).drop_nulls("node_id").with_row_index("order")
    return points.join(node_positions(con, path, points["node_id"]), on="node_id", how="inner").sort("order").drop("order")


def tagged_ways(con, path: str, where: str, params: list, box: Optional[tuple]) -> pl.DataFrame:
    """``way_id, refs, tags`` of the ways with some tags; of a common tag only the ways with a node in the box or up to ``NEAR_DEG`` from it."""
    base = f"FROM ST_ReadOSM(?) WHERE kind = 'way' AND refs IS NOT NULL AND {where}"
    near = ""
    if box is not None and con.sql(f"SELECT count(*) FROM (SELECT id {base} LIMIT {MANY_WAYS + 1})", params=[path, *params]).fetchall()[0][0] > MANY_WAYS:
        con.execute("CREATE OR REPLACE TEMP TABLE _near AS SELECT id FROM ST_ReadOSM(?) WHERE kind = 'node' AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?",
                    [path, box[0] - NEAR_DEG, box[2] + NEAR_DEG, box[1] - NEAR_DEG, box[3] + NEAR_DEG])
        con.execute(f"CREATE OR REPLACE TEMP TABLE _near_ways AS SELECT DISTINCT way_id FROM (SELECT id AS way_id, unnest(refs) AS node_id {base}) WHERE node_id IN (SELECT id FROM _near)", [path, *params])
        near = " AND id IN (SELECT way_id FROM _near_ways)"
    return con.sql(f"SELECT id AS way_id, refs, map_entries(tags) AS tags {base}{near}", params=[path, *params]).pl().unique("way_id", keep="first", maintain_order=True)


def load_ways(pbf: Union[str, Path], tags: Tags, area: Any = None) -> tuple:
    """Ways with some tags, node by node.

    Args:
        pbf: The ``.osm.pbf`` file.
        tags: See `load_features`.
        area: Keep the ways whose bounding box touches the bounding box of this area; None = the whole file.

    Returns:
        ``(ways, points)``: ``way_id, tags`` (a list of key / value pairs) and ``way_id, node_id, lon, lat`` in the order of each way.
    """
    where, params = tag_condition(tags)
    box = bounds(area)
    con = duckdb_connection()
    try:
        ways = tagged_ways(con, str(pbf), where, params, box)
        points = way_points(con, str(pbf), ways)
    finally:
        con.close()
    if box is not None:
        x0, y0, x1, y1 = box
        b = points.group_by("way_id").agg(pl.col("lon").min().alias("x0"), pl.col("lon").max().alias("x1"), pl.col("lat").min().alias("y0"), pl.col("lat").max().alias("y1"))
        points = points.join(b.filter((pl.col("x1") >= x0) & (pl.col("x0") <= x1) & (pl.col("y1") >= y0) & (pl.col("y0") <= y1)), on="way_id", how="semi", maintain_order="left")
    return ways.select("way_id", "tags").join(points, on="way_id", how="semi", maintain_order="left"), points


def read_features(path: str, tags: Tags, elements: Sequence[str], box: Optional[tuple]) -> pl.DataFrame:
    """The `features_table` of the elements with some tags in a file, those touching the box."""
    where, params = tag_condition(tags)
    con = duckdb_connection()
    try:
        within, inside = ("", []) if box is None else (" AND (kind != 'node' OR (lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?))", [box[0], box[2], box[1], box[3]])
        found = con.sql(f"SELECT kind::VARCHAR AS osm_type, id AS osm_id, map_entries(tags) AS tags, refs, ref_types::VARCHAR[] AS types, ref_roles AS roles, lon, lat FROM ST_ReadOSM(?) WHERE list_contains(?, kind::VARCHAR) AND {where}{within}",
                        params=[path, [e for e in elements if e != "way"], *params, *inside]).pl().unique(["osm_type", "osm_id"], keep="first", maintain_order=True)
        points = found.filter(pl.col("osm_type") == "node")
        tagged = tagged_ways(con, path, where, params, box) if "way" in elements else pl.DataFrame(schema={"way_id": pl.Int64, "refs": pl.List(pl.Int64), "tags": found.schema["tags"]})
        ways = tagged.select("way_id", "refs")
        relations = found.filter(pl.col("osm_type") == "relation").select("osm_id", "refs", "types", "roles")
        members = relations.explode("refs", "types", "roles", empty_as_null=True)
        wanted = members.filter(pl.col("types") == "way")["refs"]
        if len(wanted):
            con.register("_wanted_ways", pl.DataFrame({"way_id": wanted}).unique())
            extra = con.sql("SELECT id AS way_id, refs FROM ST_ReadOSM(?) WHERE kind = 'way' AND refs IS NOT NULL AND id IN (SELECT way_id FROM _wanted_ways)", params=[path]).pl()
            ways = pl.concat([ways, extra]).unique("way_id", keep="first", maintain_order=True)
        lines = way_lines(way_points(con, path, ways)) if len(ways) else {}
        node_ids = members.filter(pl.col("types") == "node")["refs"]
        nodes = {i: (x, y) for i, x, y in node_positions(con, path, node_ids).iter_rows()} if len(node_ids) else {}
    finally:
        con.close()
    geometry = {("node", i): shapely.Point(x, y) for i, x, y in points.select("osm_id", "lon", "lat").iter_rows()}
    keys = {}
    named = pl.concat([found.select("osm_type", "osm_id", "tags"), tagged.select(pl.lit("way").alias("osm_type"), pl.col("way_id").alias("osm_id"), "tags")])
    for kind, i, t in named.iter_rows():
        t = keys[kind, i] = {e["key"]: e["value"] for e in t or []}
        if kind == "way" and i in lines:
            line = lines[i]
            geometry[kind, i] = way_area(line, t)
    for i, refs, types, roles in relations.iter_rows():
        g = relation_geometry(list(zip(types or [], refs or [], roles or [])), lines, nodes)
        if g is not None:
            geometry[("relation", i)] = g
    return features_table(geometry, keys, box)
