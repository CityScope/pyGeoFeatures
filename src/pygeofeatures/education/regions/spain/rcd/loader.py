"""Spain's non-university education centres.

Centres, ownership and levels: the state register (RCD), https://www.educacion.gob.es/centros/, asked by province.
Locations: Eurostat GISCO education services, which takes them from that register, https://gisco-services.ec.europa.eu/pub/education/.
GISCO's levels for Spain are not used (secondary schools appear as tertiary). The register gives no number of students.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import pandas as pd
import polars as pl

from .....cache import folder
from .....clients.http import cached, request
from .....osm.areas import as_area, bounds
from ....columns import COLUMNS, typed

GISCO_URL = "https://gisco-services.ec.europa.eu/pub/education/last/csv/ES.csv"
RCD_URL = "https://www.educacion.gob.es/centros/buscarCentros"
#: register filters that give each column (``nivel`` codes of its search form)
FILTERS = {"level_early": ({"nivel": "111"},), "level_primary": ({"nivel": "121"},), "level_secondary": ({"nivel": "131"}, {"nivel": "133"}),
           "es_formacion_profesional": ({"nivel": "141"},), "es_concertado": ({"naturaleza": "2", "concertado": "Sí"},)}
_CODE = re.compile(r"detalleCentro\(&quot;(\d{8})&quot;\)")


def load(area: Any, detail: bool = True, cache_dir: Optional[Union[str, Path]] = None) -> gpd.GeoDataFrame:
    """The centres in an area of Spain.

    Args:
        area: GeoDataFrame, GeoSeries, geometry in EPSG:4326 or ``(west, south, east, north)``.
        detail: Ask the register for levels, vocational training and state funding (6 requests per province); else they are null.
        cache_dir: Folder of the downloads; None = the package cache.

    Returns:
        Points (EPSG:4326) with the global and ``es_`` columns of the schema; ``source_id`` is the register's code.

    Raises:
        requests.RequestException: A service refuses or keeps failing.
        RuntimeError: The register answers with something that is not a list of centres.
    """
    cache = folder("es_rcd", cache_dir)
    found = _locations(cached(GISCO_URL, cache / "gisco_es.csv", expect=b"\xef\xbb\xbfid"), area)
    codes = found["code"].to_list()
    provinces = sorted({code[:2] for code in codes}) if detail else []
    listed = {column: {c for p in provinces for f in filters for c in _listed(p, f, cache)} for column, filters in FILTERS.items()}
    table = pd.DataFrame({"name": found["name"].to_list(), "ownership": [v.lower() if v else None for v in found["public_private"]]})
    for column, members in listed.items():
        table[column] = pd.array([c in members if detail else None for c in codes], dtype="boolean")
    for column in ("level_university", "level_other_tertiary", "students"):
        table[column] = False if column == "level_university" else None
    table["source"], table["source_id"], table["es_center_type"] = "es_rcd", codes, found["facility_type"].to_list()
    table = typed(table)[[*COLUMNS, "es_formacion_profesional", "es_concertado", "es_center_type"]]
    return gpd.GeoDataFrame(table, geometry=gpd.points_from_xy(found["lon"].to_numpy(), found["lat"].to_numpy()), crs=4326)


def _locations(path: Path, area: Any) -> pl.DataFrame:
    """The rows of the GISCO file in an area, with the register ``code``."""
    west, south, east, north = bounds(area)
    table = pl.read_csv(path, infer_schema_length=0).with_columns(
        pl.col("lon", "lat").cast(pl.Float64, strict=False), code=pl.col("id").str.strip_prefix("ES_"))
    table = table.filter(pl.col("lon").is_between(west, east) & pl.col("lat").is_between(south, north))
    if len(table) and not isinstance(area, (tuple, list)):
        points = gpd.GeoSeries(gpd.points_from_xy(table["lon"].to_numpy(), table["lat"].to_numpy()), crs=4326)
        table = table.filter(pl.Series(points.intersects(as_area(area).union_all()).to_numpy()))
    return table


def _listed(province: str, filters: dict, cache: Path) -> list:
    """Codes of the centres of a province that pass a register filter, kept on disk."""
    file = cache / f"rcd_{province}_{'_'.join(f'{k}-{v}' for k, v in filters.items())}.txt"
    if file.is_file():
        return file.read_text(encoding="utf-8").split()
    page = request(RCD_URL, {"idProvincia": province, **filters}, method="GET").text
    if "Listado de centros" not in page:
        raise RuntimeError(f"{RCD_URL} did not answer with a list of centres")
    codes = _CODE.findall(page)
    part = file.with_suffix(".part")
    part.write_text("\n".join(codes), encoding="utf-8")
    part.replace(file)
    return codes
