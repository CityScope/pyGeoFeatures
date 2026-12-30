import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import Point, box

from pygeofeatures.clients import raster


def _tile(path, west, values, nodata=255):
    return raster.write(path, np.array([values], "uint8"), from_origin(west, 2.0, 1.0, 1.0), "EPSG:4326", nodata)


def test_bounds_of():
    assert raster.bounds_of((1, 2, 3, 4)) == (1.0, 2.0, 3.0, 4.0)
    assert raster.bounds_of(gpd.GeoSeries([box(1, 2, 3, 4)], crs=4326)) == (1.0, 2.0, 3.0, 4.0)
    with pytest.raises(ValueError):
        raster.bounds_of((3, 2, 1, 4))


def test_clip_snaps_to_pixels_and_mosaics(tmp_path):
    a = _tile(tmp_path / "a.tif", 0.0, [[1, 2], [3, 4]])
    b = _tile(tmp_path / "b.tif", 2.0, [[5, 6], [7, 8]])
    out = raster.clip([a, b], (1.2, 0.2, 2.5, 0.8), tmp_path / "out.tif")
    with rasterio.open(out) as src:
        assert src.read(1).tolist() == [[4, 7]]
        assert tuple(src.bounds) == (1.0, 0.0, 3.0, 1.0)


def test_clip_fills_uncovered_with_nodata(tmp_path):
    a = _tile(tmp_path / "a.tif", 0.0, [[1, 2], [3, 4]], nodata=None)
    out = raster.clip([a], (1.5, 0.5, 2.5, 0.6), tmp_path / "out.tif", nodata=9)
    with rasterio.open(out) as src:
        assert src.read(1).tolist() == [[4, 9]]
    with pytest.raises(ValueError):
        raster.clip([], (0, 0, 1, 1), tmp_path / "none.tif")


def test_sample(tmp_path):
    path = _tile(tmp_path / "a.tif", 0.0, [[1, 3], [255, 5]])
    shapes = gpd.GeoSeries([box(0, 0, 2, 2), Point(1.5, 0.5), Point(0.5, 0.5), Point(9, 9), box(0.1, 1.1, 0.2, 1.2)], crs=4326)
    got = raster.sample(path, shapes).to_numpy()
    np.testing.assert_allclose(got, [3.0, 5.0, np.nan, np.nan, 1.0])
    assert raster.sample(path, shapes, "max")[0] == 5
    with pytest.raises(ValueError):
        raster.sample(path, shapes, "mode")


def test_source_and_resolution_are_in_the_file(tmp_path):
    a = _tile(tmp_path / "a.tif", 0.0, [[1, 2], [3, 4]])
    assert raster.describe(a) == {"source": None, "resolution_m": 111320.0}
    out = raster.clip([a], (0.2, 0.2, 0.8, 0.8), tmp_path / "out.tif", source="model")
    assert raster.describe(out)["source"] == "model"
    metres = raster.write(tmp_path / "m.tif", np.zeros((1, 2, 2), "uint8"), from_origin(0, 30, 15, 15), "EPSG:32619", 255, source="gem15")
    assert raster.describe(metres) == {"source": "gem15", "resolution_m": 15.0}
