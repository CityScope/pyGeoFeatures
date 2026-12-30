"""Points of interest and green areas of several sources, best first: Overture, OpenStreetMap."""
from __future__ import annotations

from typing import Any, Iterable, Optional

import geopandas as gpd
import shapely

from .. import overture
from .worldwide import overture as ov
from .worldwide.osm import green_polygons, load_pois

#: OpenStreetMap tags of each category, as in the named queries
OSM_TAGS = {
    "school": [{"amenity": "school"}],
    "pharmacy": [{"amenity": "pharmacy"}, {"healthcare": "pharmacy"}],
    "healthcare": [{"amenity": ["hospital", "clinic", "doctors", "healthcare"]}, {"healthcare": "*"}],
    "grocery": [{"shop": ["supermarket", "grocery", "convenience"]}, {"amenity": "marketplace"}],
    "shop": [{"shop": "*"}],
    "restaurant": [{"amenity": ["restaurant", "bar", "pub", "cafe", "fast_food"]}],
    "library": [{"amenity": "library"}],
    "gym": [{"leisure": "fitness_centre"}, {"amenity": "gym"}],
    "cinema": [{"amenity": "cinema"}],
    "bus_stop": [{"highway": "bus_stop"}],
}


def _has(row: dict, tags: dict) -> bool:
    return all(row.get(k) is not None and (v == "*" or row[k] in ([v] if isinstance(v, str) else v)) for k, v in tags.items())


def _osm(categories: tuple, aoi: Any, pbf: Optional[str]) -> gpd.GeoDataFrame:
    """OSM features of the categories; one element has the first category of ``OSM_TAGS`` that it matches."""
    found = load_pois([group for c in categories for group in OSM_TAGS[c]], aoi, pbf)
    rows = list(found.drop("geometry").iter_rows(named=True))
    category = [next((c for c, groups in OSM_TAGS.items() if c in categories and any(_has(r, g) for g in groups)), None) for r in rows]
    data = {k: [r.get(k) for r in rows] for k in ("osm_type", "osm_id", "name", *ov.loader.TAG_KEYS)}
    return gpd.GeoDataFrame({**data, "id": None, "category": category}, geometry=shapely.from_wkb(found["geometry"].to_numpy()), crs=4326)


def _overture(categories: tuple, aoi: Any, cache_dir: Optional[str], release: Optional[str]) -> gpd.GeoDataFrame:
    found = ov.load_pois(categories, aoi, cache_dir, release)
    return gpd.GeoDataFrame(found.drop("geometry").to_pandas(), geometry=shapely.from_wkb(found["geometry"].to_numpy()), crs=4326)


def load_places(aoi: Any, categories: Optional[Iterable[str]] = None, sources: overture.order.Sources = None, buffer_m: float = 20.0,
                cache_dir: Optional[str] = None, pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Points of interest from several sources; one is left out when a better one of the same category is within the buffer.

    Args:
        aoi: Any form of an area.
        categories: Any of ``pygeofeatures.poi.worldwide.overture.CATEGORIES``; None = all.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Distance, in metres.
        cache_dir: Folder of the Overture cache; None = the package cache.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None chooses the source.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them. They need the column ``category``.

    Returns:
        ``category``, ``name``, ``osm_type``, ``osm_id``, ``id``, the OSM tags ``amenity``, ``shop``, ``leisure``, ``healthcare``, ``highway``,
        ``source`` and the geometry (EPSG:4326; OSM features can be areas). ``attrs["sources"]`` holds what each source gave.

    Raises:
        ValueError: Unknown category.
    """
    chosen = tuple(ov.CATEGORIES if categories is None else categories)
    if set(chosen) - set(ov.CATEGORIES):
        raise ValueError(f"categories must be among {ov.CATEGORIES}, got {chosen}")
    builtin = {"overture": lambda: _overture(chosen, aoi, cache_dir, release), "osm": lambda: _osm(chosen, aoi, pbf)}
    columns = ["category", "name", "osm_type", "osm_id", "id", *ov.loader.TAG_KEYS]
    return overture.merged(overture.resolve(sources, builtin, own, aoi, ("category",)), buffer_m, "distance", columns, "category")


def load_green_areas(aoi: Any, sources: overture.order.Sources = None, buffer_m: float = 0.0, cache_dir: Optional[str] = None,
                     pbf: Optional[str] = None, release: Optional[str] = None,
        own: overture.order.Own = None) -> gpd.GeoDataFrame:
    """Green polygons from several sources; a worse one only fills what the better ones leave free.

    The polygons are as mapped, not merged as ``green_areas`` gives them.

    Args:
        aoi: Any form of an area.
        sources: Order of the sources, see :func:`pygeofeatures.overture.resolve`. Built in: ``overture``, ``osm``.
        buffer_m: Buffer around the better polygons, in metres.
        cache_dir: Folder of the Overture cache; None = the package cache.
        pbf: ``.osm.pbf`` file of the ``osm`` source; None chooses the source.
        release: Overture release; None = the newest.
        own: ``{name: table or file}`` of your own sources. They go first, or where ``sources`` names them.

    Returns:
        ``source`` and polygons (EPSG:4326). ``attrs["sources"]`` holds what each source gave.
    """
    builtin = {"overture": lambda: ov.green_polygons(aoi, cache_dir, release), "osm": lambda: green_polygons(aoi, pbf)}
    return overture.merged(overture.resolve(sources, builtin, own, aoi), buffer_m, "clip", [])
