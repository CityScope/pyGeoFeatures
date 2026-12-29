"""Counties of the United States that meet an area (Census TIGER/Line, through ``pygris``), and retries for its server."""
from __future__ import annotations

import geopandas as gpd

#: Connecticut replaced its counties by planning regions in 2022; most data still use the counties
CONNECTICUT, LAST_COUNTIES = "09", 2021


def retry(fetch, attempts: int = 3):
    """Call a pygris fetch, discarding truncated cached TIGER zips and retrying on failure.

    A single bad Census response leaves a tiny stub zip in /tmp that pygris
    then keeps reusing for every later county of the state.
    """
    import glob
    import os
    import tempfile
    import time

    last = None
    for attempt in range(attempts):
        try:
            return fetch()
        except Exception as exc:  # pyogrio DataSourceError, HTTP errors, ...
            last = exc
            for path in glob.glob(os.path.join(tempfile.gettempdir(), "tl_*.zip")):
                try:
                    if os.path.getsize(path) < 1024:
                        os.remove(path)
                except OSError:
                    pass
            time.sleep(5 * (attempt + 1))
    raise last


def retry_years(fetch_for_year, year: int):
    """`retry` for `year`, then (if Census keeps rejecting it) for the adjacent vintages.

    Census occasionally serves a permanent "Request Rejected" stub for one
    state/year file (seen: ND blocks 2023) while neighbouring vintages are
    fine; the 2020-census block/tract geometries are the same across them.
    """
    last = None
    for y in (year, year + 1, year - 1):
        try:
            gdf = retry(lambda: fetch_for_year(y), attempts=2)
            if y != year:
                import logging

                logging.getLogger(__name__).warning(f"TIGER {year} unavailable; used {y} instead")
            return gdf
        except Exception as exc:
            last = exc
    raise last


def counties(aoi: gpd.GeoDataFrame, year: int = 2023) -> list[str]:
    """Codes of the counties that meet an area.

    Args:
        aoi: Area of interest.
        year: TIGER/Line vintage; Connecticut uses the last one with counties.

    Returns:
        5-digit FIPS codes, by state.
    """
    import pygris

    area = aoi.to_crs(4326).union_all()
    states = pygris.states(year=year, cache=False).to_crs(4326)
    out: list[str] = []
    for s in sorted(states[states.intersects(area)]["STATEFP"].astype(str)):
        c = retry_years(lambda y: pygris.counties(state=s, year=y, cache=False), LAST_COUNTIES if s == CONNECTICUT and year > LAST_COUNTIES else year).to_crs(4326)
        out += c[c.intersects(area)]["GEOID"].astype(str).tolist()
    return out
