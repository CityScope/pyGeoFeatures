"""Protected areas of Spain: the national inventory of protected natural areas (ENP) and Natura 2000 (Ministry for the Ecological Transition, MITECO).

Both are national files of the end of 2025, downloaded once (55 MB and 206 MB) from the nature data bank
https://www.miteco.gob.es/es/biodiversidad/servicios/banco-datos-naturaleza/informacion-disponible.html (free reuse, source to be cited). The peninsula with the Balearics, Ceuta and Melilla and the
Canary Islands are separate layers. Natural and regional parks, protected landscapes and Natura 2000 sites contain villages and farmland (``strict = False``). Biosphere reserves protect nothing by
themselves and are left out; so are caves and single trees without an area.
"""
from __future__ import annotations

import re
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable, Optional

import geopandas as gpd

from pygeofeatures.cache import get_data_dir
from pygeofeatures.clients.http import cached
from pygeofeatures.clients import ogc

BASE = "https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/servicios/banco-datos-naturaleza"
FILES = {"enp": f"{BASE}/enp/Enp2025_shp.zip", "natura2000": f"{BASE}/3-rn2000/PS.Natura2000_2025_gml.zip"}
#: figures that rule building out wherever they apply
STRICT = re.compile(r"^(parque nacional|reserva|microrreserva|refugio|enclave|monumento|zonas? h[uú]meda|humedal|paraje|sitio|sitio de inter|lugar de inter|[aá]rea marina)", re.I)


def tidy(g: gpd.GeoDataFrame, layer: str) -> gpd.GeoDataFrame:
    """Sites of a file as ``kind``, ``layer``, ``name``, ``strict``, ``source_id``, geometry (EPSG:4326)."""
    if layer == "enp":
        figure = g["ODESIGNATE"].astype(str)
        g = g[~figure.str.contains("biosfera", case=False) & (g["Sup_ha"] > 0.1)].reset_index(drop=True)
        name, sid, strict = g["SITE_NAME"], g["SITE_CODE_"], g["ODESIGNATE"].astype(str).str.match(STRICT)
    else:
        sid = g["localId"] if "localId" in g else g["gml_id"].astype(str).str.split(".").str[-1]
        name, strict = g["text"] if "text" in g else sid, False
    return gpd.GeoDataFrame({"kind": "protected", "layer": layer, "name": name.astype(object), "strict": strict, "source_id": sid.astype(str)}, geometry=g.geometry.make_valid(), crs=g.crs).to_crs(4326)


def _read(path: Path, layer: str, bbox: Optional[tuple]) -> list:
    """The sites of a downloaded file that meet a box (degrees)."""
    from shapely.geometry import box

    out = []
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        for n in z.namelist():
            if not n.endswith((".shp", ".gml")):
                continue
            if n.endswith(".shp"):
                src = f"/vsizip/{path}/{n}"
            else:
                src = z.extract(n, tmp)      # the GML driver writes an index next to the file
            window = None if bbox is None else gpd.GeoDataFrame(geometry=[box(*bbox)], crs=4326)
            g = gpd.read_file(src, engine="pyogrio")
            if window is not None:
                g = g[g.intersects(window.to_crs(g.crs).geometry.iloc[0])]
            if len(g):
                out.append(tidy(g, layer))
    return out


def load(aoi: Optional[gpd.GeoDataFrame] = None, layers: Optional[Iterable[str]] = None, data_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Protected areas that meet an area.

    Args:
        aoi: Area of interest; None = all Spain.
        layers: ``"enp"`` and/or ``"natura2000"``; None = both.
        data_dir: Folder of the downloaded files; None = the package's cache.

    Returns:
        ``kind``, ``layer``, ``name``, ``strict``, ``source_id``, geometry (EPSG:4326).
    """
    box = None if aoi is None else ogc.bbox_of(aoi)
    folder = Path(data_dir) if data_dir else get_data_dir("spain") / "raw" / "miteco"
    parts = []
    for k in layers or FILES:
        parts += _read(cached(FILES[k], folder / FILES[k].rsplit("/", 1)[1]), k, box)
    out = ogc.within(ogc.concat(parts), aoi)
    for column in ("kind", "layer", "name", "strict", "source_id"):   # no site in the area: the columns stay
        if column not in out:
            out[column] = []
    return out
