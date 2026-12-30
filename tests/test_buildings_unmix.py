"""Heights from a 15 m surface model, on synthetic rasters."""

import geopandas as gpd
import numpy as np
import pytest
import rasterio
import shapely
from rasterio.transform import from_origin

from pygeofeatures.buildings import unmix

TRANSFORM = from_origin(400000, 2042000, 15, 15)
SHAPE = (12, 12)


def _box(x, y, width, height):
    """Box given in metres from the upper left corner of the raster."""
    return shapely.box(400000 + x, 2042000 - y - height, 400000 + x + width, 2042000 - y)


BUILDINGS = np.array([_box(20, 20, 40, 40), _box(62, 20, 25, 40), _box(100, 100, 30, 20), _box(20, 90, 20, 50)])
HEIGHTS = np.array([30.0, 6.0, 12.0, 9.0])


def test_cover_is_exact_and_conserves_the_area():
    cover = unmix.cover_shares(BUILDINGS, TRANSFORM, SHAPE)
    assert np.allclose(np.asarray(cover.sum(axis=0)).ravel() * 225, shapely.area(BUILDINGS))
    assert cover[1 * 12 + 1, 0] == pytest.approx(100 / 225)  # corner pixel, 10 m by 10 m of building


def test_overlaps_and_buildings_outside():
    shapes = np.array([_box(0, 0, 15, 15), _box(0, 0, 15, 15), _box(-500, 0, 15, 15), shapely.Polygon()])
    cover = unmix.cover_shares(shapes, TRANSFORM, SHAPE)
    assert cover.sum(axis=1).max() == pytest.approx(1)
    assert np.asarray(cover.sum(axis=0)).ravel()[2:].tolist() == [0, 0]
    heights = unmix.unmix_heights(np.full(SHAPE, 5.0), cover)
    assert np.isnan(heights[2:]).all()


def test_unmixing_recovers_heights_that_the_plain_mean_loses():
    cover = unmix.cover_shares(BUILDINGS, TRANSFORM, SHAPE)
    pixels = (cover @ HEIGHTS).reshape(SHAPE)
    plain = unmix.unmix_heights(pixels, cover, prior_weight=100)
    solved = unmix.unmix_heights(pixels, cover, prior_weight=0.01)
    default = unmix.unmix_heights(pixels, cover)
    assert np.allclose(solved, HEIGHTS, atol=0.1)
    assert np.abs(default - HEIGHTS).mean() < 0.5 * np.abs(plain - HEIGHTS).mean()
    with pytest.raises(ValueError):
        unmix.unmix_heights(pixels, cover, prior_weight=0)


def test_unknown_pixels_are_not_filled():
    cover = unmix.cover_shares(BUILDINGS, TRANSFORM, SHAPE)
    pixels = (cover @ HEIGHTS).reshape(SHAPE)
    pixels[:, :6] = np.nan
    heights = unmix.unmix_heights(pixels, cover)
    assert np.isnan(heights[[0, 1, 3]]).tolist() == [True, True, True] and heights[2] > 6


def _footprints():
    return gpd.GeoDataFrame({"id": list("abcd")}, geometry=list(BUILDINGS), crs=32619).to_crs(4326)


def test_estimate_reads_both_bands(tmp_path, monkeypatch):
    cover = unmix.cover_shares(BUILDINGS, TRANSFORM, SHAPE)
    above = (cover @ np.array([30.0, 6.0, 12.0, 0.2])).reshape(SHAPE)
    ground = np.full(SHAPE, 50.0)

    def download(box, cache_dir, band):
        path = tmp_path / f"{band}.tif"
        with rasterio.open(path, "w", driver="GTiff", width=12, height=12, count=1, dtype="float32",
                           crs=32619, transform=TRANSFORM, nodata=-32767) as dst:
            dst.write((ground if band == "dtm" else ground + above).astype("float32"), 1)
        return path

    monkeypatch.setattr(unmix.gem15, "download", download)
    out = unmix.gem15_heights(_footprints(), tmp_path)
    assert out[0] > 25 and out[1] < 12
    assert np.isnan(out[3])  # the surface shows no building


def test_no_published_cell_is_an_error(tmp_path, monkeypatch):
    def nothing(*args, **kwargs):
        raise ValueError("no raster tile covers the area")

    monkeypatch.setattr(unmix.gem15, "download", nothing)
    with pytest.raises(ValueError):
        unmix.gem15_heights(_footprints(), tmp_path)
