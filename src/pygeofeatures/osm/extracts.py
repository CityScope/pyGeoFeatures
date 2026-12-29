"""Geofabrik extracts (``.osm.pbf``): the index, the smallest region of an area, its download, several extracts joined into one.

    from pygeofeatures.osm import download_geofabrik, merge_extracts
    pbf = download_geofabrik(aoi)          # kept in the ``osm`` cache folder; nothing is downloaded twice
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Iterable, Optional, Union

import geopandas as gpd
import requests
import shapely
from geohierarchy.naming import sanitize_filename

from ..cache import osm_folder

GEOFABRIK = "https://download.geofabrik.de/"


#: an extract on disk is used in place of the smallest one when its region is at most so many times larger
REUSE_AREA = 3.0
INDEX_DAYS = 30
logger = logging.getLogger(__name__)


def geofabrik_index(folder: Optional[str] = None) -> dict:
    """The regions of Geofabrik with their outlines and addresses (GeoJSON), kept in ``folder`` for ``INDEX_DAYS`` days; an older copy is used when the server does not answer."""
    file = Path(folder or osm_folder()) / "geofabrik_index.json"
    old = file.is_file()
    if old and time.time() - file.stat().st_mtime < INDEX_DAYS * 86400:
        return json.loads(file.read_text(encoding="utf-8"))
    try:
        response = requests.get(GEOFABRIK + "index-v1.json", timeout=120)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        if old:
            return json.loads(file.read_text(encoding="utf-8"))
        raise
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(f".{os.getpid()}.part")
    part.write_text(json.dumps(data), encoding="utf-8")
    part.replace(file)
    return data


def _file_name(region: dict) -> str:
    return f"{sanitize_filename(region.get('name', 'region'))}.osm.pbf"


def _covering_regions(index: dict, aoi_geom: shapely.Geometry, coverage_tolerance: float) -> list:
    """(area, properties) of the regions with a ``.pbf`` covering the AOI, smallest first."""
    aoi_area = aoi_geom.area
    candidates = []
    for feature in index["features"]:
        properties = feature.get("properties", {})
        if not properties.get("urls", {}).get("pbf") or not feature.get("geometry"):
            continue
        try:
            region_geom = shapely.geometry.shape(feature["geometry"])
        except Exception as e:
            logger.warning("could not process geometry for %s: %s", properties.get("name", "N/A"), e)
            continue
        uncovered_fraction = aoi_geom.difference(region_geom).area / aoi_area if aoi_area > 0 else 0.0
        if uncovered_fraction <= coverage_tolerance:
            candidates.append((region_geom.area, properties))
    return sorted(candidates, key=lambda x: x[0])


def _candidate_urls(pbf_url: str) -> Iterable[str]:
    """The "-latest" URL, then up to three newest dated files (the "-latest" link is sometimes broken)."""
    base, _, fname = pbf_url.rpartition("/")
    stem = fname.replace("-latest.osm.pbf", "")
    yield pbf_url
    try:
        listing = requests.get(base + "/", timeout=60).text
        dated = sorted(set(re.findall(rf'{re.escape(stem)}-(\d{{6}})\.osm\.pbf"', listing)), reverse=True)
    except requests.RequestException:
        dated = []
    for d in dated[:3]:
        yield f"{base}/{stem}-{d}.osm.pbf"


# Downloads go to a temporary name, resumed with HTTP Range and renamed only when
# complete, so a truncated file never looks cached.
def _try_url(url: str, part_file: str) -> tuple[bool, Optional[Exception]]:
    """Download ``url`` into ``part_file`` (resuming, 5 attempts): (success, last error)."""
    last_exc: Optional[Exception] = None
    for attempt in range(1, 6):
        try:
            done = os.path.getsize(part_file) if os.path.exists(part_file) else 0
            headers = {"Range": f"bytes={done}-"} if done else {}
            with requests.get(url, stream=True, headers=headers, timeout=120) as resp:
                if resp.status_code == 416:  # already complete
                    return True, last_exc
                resp.raise_for_status()
                mode = "ab" if (done and resp.status_code == 206) else "wb"
                with open(part_file, mode) as f:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
            return True, last_exc
        except requests.TooManyRedirects as exc:
            return False, exc  # broken "-latest" link: go straight to the next candidate
        except requests.HTTPError as exc:
            last_exc = exc
            if exc.response is not None and exc.response.status_code in (403, 404):
                break  # not there: try the next candidate
            logger.warning("attempt %d of %s failed (%s); retrying", attempt, url, exc)
            time.sleep(10 * attempt)
        except (requests.RequestException, OSError) as exc:
            last_exc = exc
            logger.warning("attempt %d of %s failed (%s); retrying", attempt, url, exc)
            time.sleep(10 * attempt)
    return False, last_exc


def _download_pbf(pbf_url: str, output_file: str) -> None:
    """Download to a per-process temp name, renamed only when complete."""
    part_file = f"{output_file}.{os.getpid()}.part"
    Path(part_file).unlink(missing_ok=True)

    last_exc: Optional[Exception] = None
    success = False
    for url in _candidate_urls(pbf_url):
        success, error = _try_url(url, part_file)
        last_exc = error or last_exc
        if success:
            logger.info("using %s", url)
            break
    if not success:
        raise last_exc if last_exc else RuntimeError("Geofabrik download failed")
    os.replace(part_file, output_file)


def local_extract(area: gpd.GeoDataFrame | gpd.GeoSeries, folder: Optional[str] = None, coverage_tolerance: float = 1e-4) -> Optional[str]:
    """The smallest extract on disk that covers an area. Nothing is downloaded but the Geofabrik index.

    Args:
        area: Area, any CRS.
        folder: Folder of the ``.osm.pbf`` files; default the ``osm`` cache folder.
        coverage_tolerance: Share of the area allowed outside the region.

    Returns:
        Path of the file, None when there is none or the index cannot be had.
    """
    folder = Path(folder or osm_folder())
    if not any(folder.glob("*.osm.pbf")):
        return None
    try:
        index = geofabrik_index(str(folder))
    except (requests.RequestException, ValueError):
        return None
    for _, region in _covering_regions(index, area.to_crs(4326).union_all(), coverage_tolerance):
        for name in (_file_name(region), region["urls"]["pbf"].rpartition("/")[2]):
            if (folder / name).is_file():
                return str(folder / name)
    return None


def download_geofabrik(
    aoi: gpd.GeoDataFrame | gpd.GeoSeries, output_folder: Optional[str] = None, coverage_tolerance: float = 1e-4
) -> str:
    """Download (once) the smallest Geofabrik extract covering an AOI.

    A file already in the folder is reused, also of a region up to ``REUSE_AREA`` times larger.

    Args:
        aoi: AOI geometry, any CRS.
        output_folder: Folder for the ``.osm.pbf``; default the ``osm`` folder of the shared cache.
        coverage_tolerance: Share of the AOI's area allowed outside the region (boundary noise).

    Returns:
        Path of the ``.osm.pbf``.

    Raises:
        ValueError: If no region covers the AOI within tolerance.
    """
    aoi = aoi.to_crs(4326)
    aoi_geom = aoi.union_all()
    if not aoi_geom.is_valid:
        logger.warning("validity problem: %s", shapely.validation.explain_validity(aoi_geom))
    if output_folder is None:
        output_folder = osm_folder()
    candidate_regions = _covering_regions(geofabrik_index(output_folder), aoi_geom, coverage_tolerance)
    if not candidate_regions:
        raise ValueError("No Geofabrik region was found to cover the AOI (within tolerance).")

    best_region = candidate_regions[0][1]
    pbf_url = best_region.get("urls", {}).get("pbf")

    os.makedirs(output_folder, exist_ok=True)
    output_file = os.path.join(output_folder, _file_name(best_region))
    # a file on disk of a somewhat larger region is used before anything is downloaded
    for area, region in candidate_regions:
        file = os.path.join(output_folder, _file_name(region))
        if area <= REUSE_AREA * candidate_regions[0][0] and os.path.exists(file):
            logger.info("%s already exists", file)
            return file

    logger.info("downloading %s from %s", best_region["name"], pbf_url)
    _download_pbf(pbf_url, output_file)
    logger.info("downloaded %s", output_file)
    return output_file


def fetch_extract(geofabrik_path: str, dest: Union[str, Path], chunk: int = 1 << 20) -> Path:
    """Download ``https://download.geofabrik.de/<geofabrik_path>`` to ``dest`` unless it exists (written under another name until it is complete).

    Args:
        geofabrik_path: Path on the server, e.g. ``europe/spain-latest.osm.pbf``.
        dest: Local file.
        chunk: Bytes read at a time.

    Returns:
        The local file.
    """
    dest = Path(dest)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.name}.{os.getpid()}.part")
    with requests.get(GEOFABRIK + geofabrik_path.lstrip("/"), stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as fh:
            for part in r.iter_content(chunk):
                fh.write(part)
    tmp.replace(dest)
    return dest


def merge_extracts(files: Iterable, out: Union[str, Path]) -> Path:
    """Join extracts of neighbouring regions into ``out``, each object once; an existing file is kept. Needs ``osmium`` (the ``osm`` extra).

    An area that crosses a region line would otherwise need the next larger extract, up to the whole country (gigabytes, and tens of gigabytes of memory).

    Args:
        files: The ``.osm.pbf`` files.
        out: The file to write.

    Returns:
        ``out``.
    """
    import osmium

    out = Path(out)
    if out.exists():
        return out
    tmp = out.with_name(out.name + ".part.osm.pbf")
    tmp.unlink(missing_ok=True)
    seen = {"n": set(), "w": set(), "r": set()}
    with osmium.SimpleWriter(str(tmp)) as w:
        for f in files:
            for o in osmium.FileProcessor(str(f)):
                k = "n" if o.is_node() else "w" if o.is_way() else "r"
                if o.id in seen[k]:
                    continue
                seen[k].add(o.id)
                w.add(o)
    tmp.rename(out)
    return out
