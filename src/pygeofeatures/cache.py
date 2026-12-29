"""Cache folders, under the root shared by all the packages (``geohierarchy.cache``).

Order for OpenStreetMap: the function's folder argument, ``PYGEOFEATURES_CACHE_DIR``, the shared settings. Files are in the ``osm`` sub-folder.
Other downloads: see `folder`.
"""
from __future__ import annotations

import os

from pathlib import Path
from typing import Optional, Union

from geohierarchy.cache import package_cache_dir

#: variable that moves only this package's cache
ENV_VAR = "PYGEOFEATURES_CACHE_DIR"
#: older variable that also holds ``osm/``; kept so that files on disk are not downloaded again
_SHARED_OSM_ENV_VAR = "URBANACCESSANALYZER_CACHE_DIR"


def osm_folder() -> str:
    """The ``osm`` cache folder (not created).

    Returns:
        Path of the folder.
    """
    env_var = ENV_VAR if os.environ.get(ENV_VAR) else _SHARED_OSM_ENV_VAR
    return str(package_cache_dir("", env_var, "osm", create=False))


def folder(namespace: str, cache_dir: Optional[Union[str, Path]] = None) -> Path:
    """A cache folder of this package, created when missing.

    Args:
        namespace: Sub-folder of the package's folder.
        cache_dir: Folder used as given instead.

    Returns:
        Path of the folder.
    """
    return package_cache_dir("pygeofeatures", ENV_VAR, namespace, cache_dir)


def default_cache_dir() -> str:
    """Default cache folder of this package (not created)."""
    return str(package_cache_dir("pygeofeatures", ENV_VAR, create=False))


def get_data_dir(country: str, data_dir: Optional[Union[str, Path]] = None) -> Path:
    """Folder of a country's raw downloads (loaders add ``raw/<source>``).

    Args:
        country: Country name (``"spain"``, ``"eu"``).
        data_dir: Folder used as given instead.

    Returns:
        The folder (not created).
    """
    return package_cache_dir("pygeofeatures", ENV_VAR, country, data_dir, create=False)
