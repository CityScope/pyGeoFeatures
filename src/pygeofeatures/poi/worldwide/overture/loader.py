"""Points of interest of Overture Maps (``place``; bus stops from ``infrastructure``) with the OpenStreetMap tags of the named queries, and green areas."""
from __future__ import annotations

from typing import Any, Iterable, Optional, Tuple

import geopandas as gpd
import pandas as pd
import polars as pl
import shapely

from .... import overture

#: the named queries of the OpenStreetMap points of interest
CATEGORIES = ("school", "healthcare", "pharmacy", "grocery", "shop", "restaurant", "library", "gym", "cinema", "bus_stop")
TAG_KEYS = ("amenity", "shop", "leisure", "healthcare", "highway")
_SCHOOL = ("school", "public_school", "private_school", "religious_school", "elementary_school", "middle_school", "high_school")
_HEALTH = ("hospital", "specialty_hospital", "health_care", "specialized_health_care", "primary_care_or_general_clinic", "pediatric_clinic", "dental_clinic",
           "vision_or_eye_care_clinic", "behavioral_or_mental_health_clinic", "outpatient_care_facility", "surgery", "physical_medicine_and_rehabilitation",
           "reproductive_perinatal_and_womens_care", "specialized_medical_facility", "diagnostics_imaging_or_lab_service", "complementary_and_alternative_medicine",
           "medical_service")
_EATING = {"restaurant": "restaurant", "casual_eatery": "restaurant", "fast_food_restaurant": "fast_food", "bar": "bar", "cafe": "cafe", "coffee_shop": "cafe"}


def category_of(basic: Optional[str], primary: Optional[str]) -> Optional[Tuple[str, str, str]]:
    """The query that an Overture place answers.

    Args:
        basic: ``basic_category``.
        primary: Primary category of the taxonomy.

    Returns:
        ``(category, OSM key, OSM value)`` or None.
    """
    if basic == "pharmacy_and_drug_store":
        return "pharmacy", "amenity", "pharmacy"
    if primary in _SCHOOL:
        return "school", "amenity", "school"
    if basic in _HEALTH:
        value = "hospital" if "hospital" in basic else "doctors" if primary == "doctors_office" else "clinic"
        return "healthcare", "amenity", value
    if primary in ("grocery_store", "supermarket"):
        return "grocery", "shop", "supermarket"
    if basic == "convenience_store":
        return "grocery", "shop", "convenience"
    if basic in ("market", "farmers_market"):
        return "grocery", "amenity", "marketplace"
    if basic in ("library", "movie_theater"):
        return ("library", "amenity", "library") if basic == "library" else ("cinema", "amenity", "cinema")
    if basic in ("gym", "fitness_studio"):
        return "gym", "leisure", "fitness_centre"
    if basic in _EATING:
        return "restaurant", "amenity", "pub" if primary in ("pub", "irish_pub") else _EATING[basic]
    if basic and (basic.endswith("_store") or basic in ("shopping", "shopping_mall", "auto_dealer")):
        return "shop", "shop", primary or basic
    return None


def load_pois(categories: Optional[Iterable[str]], bounds: Any, cache_dir: Optional[str] = None, release: Optional[str] = None,
              min_confidence: float = 0.0) -> pl.DataFrame:
    """Points of interest of some categories.

    Args:
        categories: Any of :data:`CATEGORIES`; None = all.
        bounds: Any form of an area.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.
        min_confidence: Smallest ``confidence`` of a place (0 to 1).

    Returns:
        WKB ``geometry`` (EPSG:4326), ``osm_type`` and ``osm_id`` (null), ``id``, ``name``, the tags ``amenity``, ``shop``, ``leisure``,
        ``healthcare``, ``highway`` and ``category``. Places closed for good are left out.

    Raises:
        ValueError: Unknown category.
    """
    wanted = set(CATEGORIES if categories is None else categories)
    if wanted - set(CATEGORIES):
        raise ValueError(f"categories must be among {CATEGORIES}, got {sorted(wanted - set(CATEGORIES))}")
    rows = []
    if wanted - {"bus_stop"}:
        t = overture.load("place", bounds, cache_dir=cache_dir, release=release)
        t = t[(t["operating_status"] != "permanently_closed") & (t["confidence"].fillna(0) >= min_confidence)]
        for ident, name, basic, primary, geometry in zip(t["id"], t["name"], t["category"], t["category_primary"], t.geometry):
            found = category_of(basic, primary)
            if found and found[0] in wanted:
                rows.append((ident, name, found, geometry))
    if "bus_stop" in wanted:
        t = overture.load("infrastructure", bounds, cache_dir=cache_dir, release=release)
        t = t[t["class"] == "bus_stop"]
        rows += [(i, n, ("bus_stop", "highway", "bus_stop"), g) for i, n, g in zip(t["id"], t["name"], t.geometry)]
    data = {"geometry": [shapely.to_wkb(r[3]) for r in rows], "osm_type": [None] * len(rows), "osm_id": [None] * len(rows), "id": [r[0] for r in rows],
            "name": [r[1] for r in rows], **{k: [r[2][2] if r[2][1] == k else None for r in rows] for k in TAG_KEYS}, "category": [r[2][0] for r in rows]}
    return pl.DataFrame(data, schema={"geometry": pl.Binary, "osm_type": pl.Utf8, "osm_id": pl.Int64, **{k: pl.Utf8 for k in ("id", "name", *TAG_KEYS, "category")}})


def green_polygons(bounds: Any, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """Parks, gardens, forests and grass as mapped, without merging.

    Args:
        bounds: Any form of an area.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        Polygons (EPSG:4326).
    """
    parts = []
    for theme, classes in (("land_use", ("park", "garden", "grass", "greenfield", "forest")), ("land", ("forest",))):
        t = overture.load(theme, bounds, cache_dir=cache_dir, release=release)
        t = t[t["class"].isin(classes) & t.geometry.geom_type.isin(("Polygon", "MultiPolygon"))]
        parts.append(t[["geometry"]])
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=4326)
