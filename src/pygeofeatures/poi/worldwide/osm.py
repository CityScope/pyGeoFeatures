"""Points of interest and green areas from OpenStreetMap: features by tag (`load_pois` and wrappers such as `schools`).

Downloads and reads are cached; very small areas without an extract are asked to Overpass.
Tags: https://wiki.openstreetmap.org/wiki/Map_features.
"""
from __future__ import annotations

from typing import Callable, Optional

import geopandas as gpd
import polars as pl
import shapely

from ...osm import load_features, tag_columns


def load_pois(tags: object, bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """The OSM features with some tags that touch an area.

    Args:
        tags: ``{key: value}``, ``{key: [values]}`` or ``{key: "*"}`` for any
            value; all the tags of a mapping must be there. A list of mappings
            asks for any of them, e.g.
            ``[{"amenity": ["pharmacy", "dentist"]}, {"healthcare": "*"}]``.
        bounds: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or
            ``(west, south, east, north)``.
        pbf_path: The ``.osm.pbf`` file; None finds the smallest Geofabrik
            extract of the area in the shared cache, downloaded if missing.

    Returns:
        One row per feature: WKB ``geometry`` (EPSG:4326), ``osm_type``,
        ``osm_id`` and one column per OSM tag.
    """
    return tag_columns(load_features(tags, bounds, pbf_path))


def _gdf_to_polars(gdf: gpd.GeoDataFrame) -> pl.DataFrame:
    """Convert a GeoDataFrame to a Polars DataFrame with a WKB ``geometry`` column.

    This is the sanctioned conversion point from the geopandas I/O boundary
    into the package's internal Polars representation.

    Args:
        gdf: Source GeoDataFrame.

    Returns:
        Polars DataFrame with all non-geometry columns preserved and a binary
        ``geometry`` column holding WKB.
    """
    wkb = shapely.to_wkb(gdf.geometry.to_numpy())
    df = pl.from_pandas(gdf.drop(columns=[gdf.geometry.name]))
    return df.with_columns(pl.Series("geometry", wkb, dtype=pl.Binary))


GREEN_TAGS = [{"leisure": ["garden", "park"]}, {"landuse": ["greenfield", "grass", "forest"]}]


def green_polygons(bounds: object, pbf_path: Optional[str] = None) -> gpd.GeoDataFrame:
    """Parks, gardens, forests and grass of OSM as mapped, without merging.

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        Polygons (EPSG:4326).
    """
    return _polars_wkb_to_gdf(load_features(GREEN_TAGS, bounds, pbf_path).select("geometry"), crs=4326)


def green_areas(bounds: object, min_area: float = 200, min_width: float = 10, buffer: float = 5, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read green-space polygons (parks, gardens, forests, grass) from OSM.

    Applies an erosion-dilation-erosion sequence (shrink by ``min_width``,
    grow back by ``buffer + min_width``, shrink by ``buffer``) to merge
    adjacent slivers and drop features narrower than ``min_width``, matching
    common walkable-green-space definitions used in accessibility studies.

    Args:
        bounds: AOI geometry.
        min_area: Minimum polygon area (m²) to keep.
        min_width: Minimum feature width (m) to keep (erosion radius).
        buffer: Extra buffer (m) applied during the dilation step.
        pbf_path: See :func:`load_pois`.

    Returns:
        Polars DataFrame with a WKB ``geometry`` column, in the CRS of ``bounds``.
    """
    gdf = green_polygons(bounds, pbf_path)
    out_crs = getattr(bounds, "crs", None) or 4326
    if gdf.empty:
        return _gdf_to_polars(gdf.to_crs(out_crs))
    crs = gdf.estimate_utm_crs()
    gdf = gdf.to_crs(crs)
    gdf = gdf[gdf.geometry.area > min_area]
    merged = gdf.geometry.union_all()
    merged = shapely.buffer(merged, -min_width, quad_segs=2)
    merged = shapely.buffer(merged, buffer + min_width, quad_segs=2)
    merged = shapely.buffer(merged, -buffer, quad_segs=2)
    result = gpd.GeoDataFrame({}, geometry=shapely.get_parts(merged), crs=crs).to_crs(out_crs)
    return _gdf_to_polars(result)


def _polars_wkb_to_gdf(df: pl.DataFrame, crs) -> gpd.GeoDataFrame:
    """Reconstruct a GeoDataFrame from a Polars DataFrame with a WKB ``geometry`` column."""
    geom = shapely.from_wkb(df["geometry"].to_numpy())
    return gpd.GeoDataFrame(df.drop("geometry").to_pandas(), geometry=geom, crs=crs)


def bus_stops(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read bus stop points from OSM (``highway=bus_stop``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"highway": "bus_stop"}, bounds, pbf_path)


def schools(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read school points/polygons from OSM (``amenity=school``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"amenity": "school"}, bounds, pbf_path)


def healthcare(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read healthcare facilities from OSM (hospitals, clinics, doctors, ``healthcare=*``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois([{"amenity": ["hospital", "clinic", "doctors", "healthcare"]}, {"healthcare": "*"}], bounds, pbf_path)


def groceries(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read grocery/supermarket/market POIs from OSM (``shop=supermarket|grocery|convenience``, ``amenity=marketplace``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois([{"shop": ["supermarket", "grocery", "convenience"]}, {"amenity": "marketplace"}], bounds, pbf_path)


def shops(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read all shop POIs from OSM (``shop=*``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"shop": "*"}, bounds, pbf_path)


def restaurants(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read restaurant/bar/pub/cafe/fast-food POIs from OSM (``amenity=...``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"amenity": ["restaurant", "bar", "pub", "cafe", "fast_food"]}, bounds, pbf_path)


def libraries(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read library POIs from OSM (``amenity=library``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"amenity": "library"}, bounds, pbf_path)


def pharmacies(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read pharmacy POIs from OSM (``amenity=pharmacy``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"amenity": "pharmacy"}, bounds, pbf_path)


def gyms(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read gym POIs from OSM (``leisure=fitness_centre``, ``amenity=gym``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois([{"leisure": "fitness_centre"}, {"amenity": "gym"}], bounds, pbf_path)


def cinemas(bounds: object, pbf_path: Optional[str] = None) -> pl.DataFrame:
    """Read cinema POIs from OSM (``amenity=cinema``).

    Args:
        bounds: See :func:`load_pois`.
        pbf_path: See :func:`load_pois`.

    Returns:
        One row per POI (WKB geometry in EPSG:4326 and its OSM tags).
    """
    return load_pois({"amenity": "cinema"}, bounds, pbf_path)


def tag_query(key: str, value: str) -> Callable:
    """Build a POI query function for any OSM tag, e.g. ``tag_query("amenity", "dentist")``.

    The returned function has the same signature as the named queries above
    (:func:`schools`, :func:`groceries`, ...):
    ``query(bounds, pbf_path=None) -> pl.DataFrame``. Use ``value="*"`` to
    match any value of ``key``.
    Tag reference: https://wiki.openstreetmap.org/wiki/Map_features

    Args:
        key: OSM tag key, e.g. ``"amenity"``.
        value: Tag value, or ``"*"`` for any value.

    Returns:
        A function ``query(bounds, pbf_path=None) -> pl.DataFrame``.
    """

    def _query(bounds, pbf_path: Optional[str] = None) -> pl.DataFrame:
        return load_pois({key: value}, bounds, pbf_path)

    _query.__name__ = f"{key}_{value}".replace("*", "any")
    return _query
