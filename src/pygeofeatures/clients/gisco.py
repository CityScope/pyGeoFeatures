"""NUTS regions of Eurostat GISCO: one GeoPackage per vintage (28 MB, every country and level), downloaded once."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Optional, Union

import geopandas as gpd

from pygeofeatures.cache import get_data_dir
from pygeofeatures.clients.resumable import download

#: Eurostat -> ISO 3166-1 alpha-2 where they differ.
EUROSTAT_TO_ISO2: Dict[str, str] = {"EL": "GR", "UK": "GB"}
ISO2_TO_EUROSTAT: Dict[str, str] = {v: k for k, v in EUROSTAT_TO_ISO2.items()}

GISCO = "https://gisco-services.ec.europa.eu/distribution/v2"
#: NUTS boundaries (all levels 0-3 in one file, column ``LEVL_CODE``), 1:1 million, EPSG:4326.
NUTS_GPKG_URL = GISCO + "/nuts/gpkg/NUTS_RG_01M_{year}_4326.gpkg"
NUTS_YEARS = [2024, 2021, 2016]


def to_eurostat(code: str) -> str:
    """Eurostat two-letter country code from an ISO 3166-1 alpha-2 (or Eurostat) code.

    Args:
        code: ``"GR"`` or ``"EL"``, ``"ES"``...

    Returns:
        The Eurostat code (``"EL"`` for Greece).
    """
    code = code.upper()
    return ISO2_TO_EUROSTAT.get(code, code)


def countries_filter(countries: Union[None, str, Iterable[str]], column: str = "CNTR_CODE") -> Optional[str]:
    """SQL filter of the GISCO files for some countries.

    Args:
        countries: Eurostat or ISO2 code(s); ``None`` for every country.
        column: Column of the country code.

    Returns:
        The filter, or None.
    """
    codes = [to_eurostat(c) for c in ([countries] if isinstance(countries, str) else countries or [])]
    return f"{column} IN ({', '.join(repr(c) for c in codes)})" if codes else None


def nuts_file(year: int = 2024, data_dir: Optional[str] = None) -> Path:
    """Path of the cached GISCO NUTS GeoPackage of ``year`` (downloaded on first use).

    Args:
        year: NUTS vintage, one of :data:`NUTS_YEARS`.
        data_dir: Root of the raw cache (default: the cache of this package, ``eu``).

    Returns:
        Local path of the GeoPackage.
    """
    if year not in NUTS_YEARS:
        raise ValueError(f"NUTS year {year} not wired; use one of {NUTS_YEARS}")
    return download(NUTS_GPKG_URL.format(year=year), get_data_dir("eu", data_dir) / "raw" / "gisco_nuts")


def nuts(level: int, countries: Optional[Union[str, Iterable[str]]] = None, year: int = 2024, data_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """NUTS regions of one level.

    Args:
        level: 0 (country), 1, 2 or 3.
        countries: Eurostat or ISO2 country code(s); ``None`` for every country in the file.
        year: NUTS vintage.
        data_dir: Root of the raw cache.

    Returns:
        GeoDataFrame with ``GEOID`` (NUTS id), ``country``, ``name``, ``nuts_level``, ``geometry`` (EPSG:4326).
    """
    if level not in (0, 1, 2, 3):
        raise ValueError("NUTS level must be 0, 1, 2 or 3")
    keep = countries_filter(countries)
    where = f"LEVL_CODE = {int(level)}" + (f" AND {keep}" if keep else "")
    g = gpd.read_file(nuts_file(year, data_dir), where=where)
    g = g.rename(columns={"NUTS_ID": "GEOID", "CNTR_CODE": "country", "NAME_LATN": "name", "LEVL_CODE": "nuts_level"})
    return g[["GEOID", "country", "name", "nuts_level", "geometry"]].to_crs(4326).reset_index(drop=True)
