"""Download the database once and read the faults of an area."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import geopandas as gpd
import shapely

from .....cache import default_cache_dir
from .....clients.raster import bounds_of
from .....clients.resumable import download
from ...table import standardize

URL = "https://raw.githubusercontent.com/GEMScienceTools/gem-global-active-faults/master/geojson/gem_active_faults_harmonized.geojson"
MAPPING = {
    "fault_name": "name", "slip_sense": "slip_type", "dip_deg": "average_dip", "rake_deg": "average_rake",
    "dip_direction_deg": "dip_dir", "upper_depth_km": "upper_seis_depth", "lower_depth_km": "lower_seis_depth",
    "net_slip_rate_mm_yr": "net_slip_rate", "strike_slip_rate_mm_yr": "strike_slip_rate",
    "vert_sep_rate_mm_yr": "vert_sep_rate", "shortening_rate_mm_yr": "shortening_rate",
}


def load(aoi: Any, cache_dir: Optional[Union[str, Path]] = None) -> gpd.GeoDataFrame:
    """Faults whose trace intersects the box of the area.

    Args:
        aoi: Area of interest.
        cache_dir: Cache folder; ``None`` = the package's cache.

    Returns:
        Lines with the common columns and the published ones. ``fault_id`` is ``gem/<row of the file>``.
    """
    box = bounds_of(aoi)
    path = download(URL, Path(cache_dir or default_cache_dir()) / "geology" / "gem_faults")
    table = gpd.read_file(path, bbox=box, engine="pyogrio", fid_as_index=True)
    table = table[table.intersects(shapely.box(*box))]
    ids = [f"gem/{i}" for i in table.index]
    mapping = {k: v for k, v in MAPPING.items() if v in table.columns}
    out = standardize(table, mapping, "gem")
    out["fault_id"] = ids
    return out
