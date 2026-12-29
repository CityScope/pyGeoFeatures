"""Railway, metro and tram tracks of OpenStreetMap, with what each stretch is: underground, on a bridge or at grade.

    from pygeofeatures.transport.railways.worldwide.osm import download_railways, load_railways
    tracks = download_railways(aoi)                      # finds and downloads the smallest Geofabrik extract that covers the area
    tracks = load_railways("massachusetts.osm.pbf", aoi)   # or from a file on disk

A row is an OSM way: ``way_id``, ``kind`` (the ``railway`` tag), ``alignment``, ``name``, ``service`` (siding, crossover ...), ``length_m`` and ``geometry`` (WKB line, EPSG:4326). Each track of a
double line is its own way in OSM. Tracks under construction or out of use carry other ``railway`` values and are not read; sidings, yards and crossovers
(any ``service`` tag) are left out unless asked for.

Tags: https://wiki.openstreetmap.org/wiki/Key:railway, https://wiki.openstreetmap.org/wiki/Key:tunnel, https://wiki.openstreetmap.org/wiki/Key:bridge
"""
from __future__ import annotations
from typing import Any

from typing import Iterable, Optional, Union

import geopandas as gpd
import numpy as np
import polars as pl
import shapely
from pygeofeatures.osm import download_geofabrik, load_ways

EARTH_RADIUS_M = 6_371_008.8

#: the ``railway`` values that are tracks in use
RAILWAY_KINDS = ("rail", "light_rail", "subway", "tram", "narrow_gauge", "monorail", "funicular")
#: the values of ``alignment``
ALIGNMENTS = ("underground", "bridge", "overground")
#: ``tunnel`` values that are not a tunnel dug for the track
NOT_A_TUNNEL = ("no", "building_passage", "avalanche_protector")
SCHEMA = {"way_id": pl.Int64, "kind": pl.Utf8, "alignment": pl.Utf8, "name": pl.Utf8, "service": pl.Utf8, "length_m": pl.Float64, "geometry": pl.Binary}


def load_railways(pbf_path: Union[str, Iterable[str]], aoi: Optional[gpd.GeoDataFrame | gpd.GeoSeries] = None, kinds: Iterable[str] = RAILWAY_KINDS,
                  service_tracks: bool = False) -> pl.DataFrame:
    """The tracks of one or several ``.osm.pbf`` extracts.

    Args:
        pbf_path: Extract, or several (a way that two of them hold counts once).
        aoi: Keep the ways that touch the bounding box of this area; None = the whole file.
        kinds: ``railway`` values to read.
        service_tracks: Also the sidings, yards, spurs and crossovers.

    Returns:
        A DataFrame with the columns of ``SCHEMA``.
    """
    paths = [pbf_path] if isinstance(pbf_path, (str, bytes)) or hasattr(pbf_path, "__fspath__") else list(pbf_path)
    parts = [_read_one(str(p), aoi, tuple(kinds), service_tracks) for p in paths]
    out = pl.concat(parts) if parts else pl.DataFrame(schema=SCHEMA)
    return out.unique("way_id", keep="first", maintain_order=True)


def download_railways(aoi: gpd.GeoDataFrame | gpd.GeoSeries, output_folder: Optional[str] = None, **kwargs: Any) -> pl.DataFrame:
    """`load_railways` of the smallest Geofabrik extract that covers ``aoi``, downloaded when it is not in the folder yet (`pygeofeatures.osm.download_geofabrik`)."""
    return load_railways(download_geofabrik(aoi, output_folder), aoi, **kwargs)


def _read_one(path: str, aoi, kinds: tuple, service_tracks: bool) -> pl.DataFrame:
    ways, points = load_ways(path, {"railway": list(kinds)}, aoi)
    if ways.is_empty():
        return pl.DataFrame(schema=SCHEMA)
    def tag(key):
        return pl.col("tags").list.eval(pl.element().filter(pl.element().struct.field("key") == key).struct.field("value")).list.first().alias(key)

    ways = ways.select("way_id", *[tag(k) for k in ("railway", "tunnel", "bridge", "location", "name", "service")]).rename({"railway": "kind"})
    if not service_tracks:
        ways = ways.filter(pl.col("service").is_null())
        points = points.join(ways, on="way_id", how="semi", maintain_order="left")
    points = points.filter(pl.len().over("way_id") >= 2)
    if points.is_empty():
        return pl.DataFrame(schema=SCHEMA)
    lat, lon = pl.col("lat").radians(), pl.col("lon").radians()
    before_lat, before_lon = lat.shift(1).over("way_id"), lon.shift(1).over("way_id")
    a = ((lat - before_lat) / 2).sin() ** 2 + lat.cos() * before_lat.cos() * ((lon - before_lon) / 2).sin() ** 2
    points = points.with_columns((2 * EARTH_RADIUS_M * a.sqrt().arcsin()).fill_null(0.0).alias("step"))
    index = points["way_id"].rle_id().to_numpy()
    lines = shapely.linestrings(points.select("lon", "lat").to_numpy(), indices=index.astype(np.int64))
    out = points.group_by("way_id", maintain_order=True).agg(pl.col("step").sum().alias("length_m")).with_columns(pl.Series("geometry", shapely.to_wkb(lines), dtype=pl.Binary))
    under = (pl.col("tunnel").is_not_null() & ~pl.col("tunnel").is_in(NOT_A_TUNNEL)) | (pl.col("location") == "underground")
    above = pl.col("bridge").is_not_null() & (pl.col("bridge") != "no")
    tags = ways.select("way_id", "kind", "name", "service", pl.when(under.fill_null(False)).then(pl.lit("underground")).when(above).then(pl.lit("bridge")).otherwise(pl.lit("overground")).alias("alignment"))
    return out.join(tags, on="way_id", how="left", maintain_order="left").select([pl.col(c).cast(t) for c, t in SCHEMA.items()])
