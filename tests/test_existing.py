"""`buildings.existing_share` on a synthetic stock."""
import geopandas as gpd
import h3
import numpy as np
from shapely.geometry import Point, box

from pygeofeatures.buildings import existing_share


def test_existing_share():
    far = box(2.0, 41.0, 2.0001, 41.0001)
    b = gpd.GeoDataFrame({"built_area_m2": [100.0, 300.0, 100.0, np.nan], "year_built": [2000.0, 2015.0, np.nan, 2030.0]},
                         geometry=[Point(-3.7, 40.4), Point(-3.7, 40.4), Point(-3.7, 40.4), far], crs=4326)
    t = existing_share(b, 9, [2021, 2010])
    cell = h3.latlng_to_cell(40.4, -3.7, 9)
    got = {(c, y): s for c, y, s in t.iter_rows()}
    assert got[(cell, 2010)] == 0.4 and got[(cell, 2021)] == 1.0
    assert t.height == 4 and sorted(t["year"].unique().to_list()) == [2010, 2021]
    assert got[(h3.latlng_to_cell(41.00005, 2.00005, 9), 2010)] == 1.0   # no floor area
    assert existing_share(b.iloc[:0], 9, [2010]).height == 0
