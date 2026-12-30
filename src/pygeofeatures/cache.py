"""Cache folders, under the root of geohierarchy (``geohierarchy.cache``).

Order for OpenStreetMap: the function's folder argument, ``PYGEOFEATURES_CACHE_DIR``, the shared settings. Files are in the ``osm`` sub-folder.
Other downloads: see `folder`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from geohierarchy.cache import package_cache_dir

#: variable that moves only this package's cache
ENV_VAR = "PYGEOFEATURES_CACHE_DIR"


def osm_folder() -> str:
    """The ``osm`` cache folder (not created).

    Returns:
        Path of the folder.
    """
    return str(package_cache_dir("", ENV_VAR, "osm", create=False))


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
