"""Elevation (DEM) downloaders (``pygeofeatures.terrain``): one function per use, sources in ``worldwide/`` (global) and ``regions/`` (a
national model finer than the global ones, when one is added).

    from pygeofeatures import terrain
    path = terrain.load(aoi, cache_dir)                    # a GeoTIFF of the AOI's bounding box (Copernicus GLO-30 by default), cached
    path = terrain.load(aoi, cache_dir, source="SRTMGL1")  # another global model of OpenTopography
    path = terrain.load(aoi, cache_dir, source="gedtm30")  # a model that needs no key (``PUBLIC_MODELS``)
    dem.write_terrarium_tiles(path, "tiles/", bounds)  # the DEM as terrarium PNG tiles (z/x/y.png) for a map's 3D terrain

``terrain.copernicus_dem``, ``terrain.fabdem``, ``terrain.gedtm30`` and ``terrain.gem15`` (15 m, the finest) each have a ``download(aoi)`` that needs no key.
FABDEM is for non commercial use only (CC BY-NC-SA 4.0), so it is used only when named.

The default source (OpenTopography) needs a free API key: sign up at https://opentopography.org, then request a key on the account page. It is
read from the environment variable OPENTOPOGRAPHY_API_KEY or the entry ``opentopography`` of ``~/.config/ptlos/api_keys.json``.
"""
from __future__ import annotations
from typing import Union, Optional

from pathlib import Path

import geopandas as gpd

from ..clients.raster import bounds_of
from .worldwide import copernicus_dem, fabdem, gedtm30, gem15

#: DEM models of the global source, by OpenTopography name: resolution and what they are
MODELS = {"COP30": "Copernicus GLO-30, 30 m (default)", "COP90": "Copernicus GLO-90, 90 m", "SRTMGL1": "SRTM, 30 m (60N-56S)",
          "SRTMGL3": "SRTM, 90 m (60N-56S)", "AW3D30": "ALOS World 3D, 30 m"}
DEFAULT_MODEL = "COP30"
#: models read from public files without a key: what they are and their licence
PUBLIC_MODELS = {"copernicus": "Copernicus GLO-30, surface model, free with attribution",
                 "fabdem": "FABDEM V1-2, bare earth, CC BY-NC-SA 4.0 (non commercial)",
                 "gedtm30": "GEDTM30 v1.2, bare earth, CC BY 4.0",
                 "gem15": "GEM-15 v1.1, 15 m, bare earth, CC BY 4.0",
                 "gem15_dsm": "GEM-15 v1.1, 15 m, surface model, CC BY 4.0"}
_PUBLIC_LOADERS = {"copernicus": copernicus_dem, "fabdem": fabdem, "gedtm30": gedtm30, "gem15": gem15, "gem15_dsm": gem15}


def cache_root(cache_dir: Optional[Union[str, Path]]) -> Path:
    """The DEM cache folder (created): ``<cache_dir or the package's cache>/geography/dem``."""
    from pygeofeatures.cache import default_cache_dir

    d = Path(cache_dir or default_cache_dir()) / "geography" / "dem"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(aoi: gpd.GeoDataFrame, cache_dir: Optional[Union[str, Path]] = None, source: str = DEFAULT_MODEL, margin: float = 0.05, refresh: bool = False) -> Path:
    """The GeoTIFF DEM of the AOI's bounding box (plus `margin` of its size), downloaded once and kept in the cache.

    Args:
        aoi: Area of interest.
        cache_dir: Cache folder; ``None`` = the package's cache.
        source: A key of ``MODELS`` (OpenTopography) or of ``PUBLIC_MODELS`` (no key).
        margin: Extra border as a share of the box size.
        refresh: Download again even when cached.

    Returns:
        The path of the GeoTIFF.
    """
    if source in _PUBLIC_LOADERS:
        west, south, east, north = bounds_of(aoi)
        dx, dy = (east - west) * margin, (north - south) * margin
        options = {"band": "dsm"} if source == "gem15_dsm" else {}
        return _PUBLIC_LOADERS[source].download((west - dx, south - dy, east + dx, north + dy), cache_dir, refresh, **options)

    from .worldwide.opentopography.loader import load as _load

    if source not in MODELS:
        raise ValueError(f"source must be one of {[*MODELS, *PUBLIC_MODELS]}, not {source!r}")
    return _load(aoi, cache_root(cache_dir), source, margin, refresh)


from .tiles import write_terrarium_tiles  # noqa: E402

__all__ = ["DEFAULT_MODEL", "MODELS", "PUBLIC_MODELS", "cache_root", "copernicus_dem", "fabdem", "gedtm30", "gem15", "load", "write_terrarium_tiles"]
