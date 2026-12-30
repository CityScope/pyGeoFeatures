"""Land use from Overture Maps (``land_use``, ``land``, ``water``, ``infrastructure``) with the kinds of :mod:`pygeofeatures.landuse.worldwide.osm`."""
from __future__ import annotations

from typing import Any, Mapping, Optional

import geopandas as gpd
import pandas as pd

from .... import overture
from ..osm.loader import _BIOSPHERE, CLASSES

_CLASSES = {
    "industrial": ("industrial", "quarry", "landfill", "port", "harbour", "railway", "depot", "military", "barracks", "base", "airfield", "naval_base", "range", "training_area",
                   "danger_area", "aerodrome", "airport", "apron", "runway", "terminal", "plant", "substation", "wastewater_plant", "water_works", "works"),
    "public": ("education", "institutional", "religious", "cemetery", "grave_yard", "university", "college", "school", "kindergarten", "hospital", "clinic", "stadium",
               "sports_centre", "sports_hall", "golf_course", "marina", "museum", "zoo", "theme_park"),
    "residential": ("residential",),
    "commercial": ("commercial", "retail"),
    "farmland": ("farmland", "farmyard", "meadow", "orchard", "vineyard", "allotments", "plant_nursery", "greenhouse_horticulture"),
    "park": ("park", "common", "recreation_ground", "village_green"),
    "forest": ("forest", "wood"),
}
_KIND = {value: kind for kind, values in _CLASSES.items() for value in values}
#: infrastructure classes that take land
_INFRASTRUCTURE = {**{c: "industrial" for c in ("airport", "regional_airport", "international_airport", "municipal_airport", "private_airport", "military_airport",
                                                "apron", "runway", "plant", "substation", "water_works", "wastewater_plant")}, "bus_station": "public"}


def kind_of(theme: str, subtype: Optional[str], cls: Optional[str], tags: Mapping, name: Optional[str] = None) -> Optional[str]:
    """The land use kind of an Overture polygon, or None.

    Args:
        theme: ``land_use``, ``land``, ``water`` or ``infrastructure``.
        subtype: Its ``subtype``.
        cls: Its ``class``.
        tags: Its ``source_tags``.
        name: Its name.

    Returns:
        One of :data:`pygeofeatures.landuse.worldwide.osm.KINDS`.
    """
    private = tags.get("access") in ("private", "no")
    if theme == "water":
        if subtype == "ocean":
            return "sea"
        return None if private or subtype == "physical" or cls in ("swimming_pool", "reflecting_pool", "fountain") else "water"
    if theme == "infrastructure":
        return _INFRASTRUCTURE.get(cls)
    if theme == "land":
        return "forest" if not private and (subtype == "forest" or cls in ("forest", "wood")) else None
    if subtype in ("military", "resource_extraction", "landfill"):
        return "industrial"
    if subtype == "protected":
        text = " ".join([name or "", tags.get("protection_title", ""), tags.get("designation", "")])
        return None if private or cls == "aboriginal_land" or _BIOSPHERE.search(text) else "protected"
    kind = _KIND.get(cls)
    return None if private and kind not in ("industrial", "public") else kind


def load(aoi: Any, cache_dir: Optional[str] = None, release: Optional[str] = None) -> gpd.GeoDataFrame:
    """The land use areas that touch an area, the sea included.

    Args:
        aoi: Any form of an area.
        cache_dir: Folder of the cache; None = the package cache.
        release: Overture release; None = the newest.

    Returns:
        ``kind`` and the polygons (EPSG:4326), in the order of ``CLASSES``.
    """
    parts = []
    for theme in ("land_use", "land", "water", "infrastructure"):
        t = overture.load(theme, aoi, cache_dir=cache_dir, release=release)
        t = t[t.geometry.geom_type.isin(("Polygon", "MultiPolygon"))]
        kinds = [kind_of(theme, s, c, tags or {}, n) for s, c, tags, n in zip(t["subtype"], t["class"], t.get("source_tags", [{}] * len(t)), t["name"])]
        parts.append(gpd.GeoDataFrame({"kind": pd.Series(kinds, dtype=object)}, geometry=t.geometry.to_numpy(), crs=4326))
    out = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326).dropna(subset=["kind"])
    return out.sort_values("kind", key=lambda s: s.map(CLASSES.index), kind="stable").reset_index(drop=True)
