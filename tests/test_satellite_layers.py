import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from pygeofeatures import terrain
from pygeofeatures.clients.raster import write
from pygeofeatures.terrain.worldwide import window
from pygeofeatures.terrain.worldwide.copernicus_dem import loader as dem
from pygeofeatures.terrain.worldwide.fabdem import loader as fabdem
from pygeofeatures.terrain.worldwide.gedtm30 import loader as gedtm30
from pygeofeatures.terrain.worldwide.gem15 import loader as gem15

BOX = (-79.52, 8.96, -79.50, 9.01)


def test_tile_names():
    assert [u.rsplit("/", 1)[-1] for u in dem._tiles(BOX)] == [
        "Copernicus_DSM_COG_10_N08_00_W080_00_DEM.tif", "Copernicus_DSM_COG_10_N09_00_W080_00_DEM.tif"]


def test_cached_file_needs_no_network(tmp_path):
    first = terrain.copernicus_dem.download
    from pygeofeatures.clients.raster import area_key

    path = tmp_path / "geography" / "copernicus_dem" / f"glo30_{area_key(BOX)}.tif"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")
    assert first(BOX, tmp_path) == path


def test_fabdem_tile_names():
    (url, member), = fabdem._tiles((-69.96, 18.45, -69.93, 18.47))
    assert url.endswith("N10W070-N20W060_FABDEM_V1-2.zip") and member == "N18W070_FABDEM_V1-2.tif"
    (url, member), = fabdem._tiles((5.1, -0.9, 5.2, -0.8))
    assert url.endswith("S10E000-N00E010_FABDEM_V1-2.zip") and member == "S01E005_FABDEM_V1-2.tif"
    assert window.corners((-0.5, -0.5, 0.5, 0.5), 10) == [(-10, -10), (-10, 0), (0, -10), (0, 0)]


@pytest.mark.parametrize("module", [fabdem, gedtm30])
def test_window_of_a_local_tile(module, monkeypatch, tmp_path):
    tile = write(tmp_path / "tile.tif", np.full((1, 20, 20), 7.0, "float32"), from_origin(-80, 10, 0.1, 0.1), "EPSG:4326", -9999)
    monkeypatch.setattr(module, "_published" if module is fabdem else "_tiles", lambda box: [tile])
    with rasterio.open(module.download(BOX, tmp_path)) as src:
        assert src.nodata == window.NODATA and np.unique(src.read(1)).tolist() == [7.0]


def test_outside_gedtm30_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        terrain.gedtm30.download((0.0, -80.0, 0.1, -79.9), tmp_path)


@pytest.mark.parametrize("lat, lon, name", [(8, -80, "p0_m80/wm80s8"), (-4, 10, "m10_p10/w10sm4"), (40, 0, "p40_p0/w0s40"), (42, -1, "p40_m10/wm1s42"),
                                            (-12, -77, "m20_m80/wm77sm12")])
def test_gem15_cell_names(lat, lon, name):
    assert gem15.tile_url(lat, lon, "dsm").endswith(f"/gem-15_v1.1.0/{name}/dsm/zall/mosaic.tif")


def test_gem15_joins_utm_zones_and_keeps_the_pixels(monkeypatch, tmp_path):
    # the border of zones 17 and 18 is at 78 W; the first tile has a hole that the other fills
    values = np.stack([np.arange(400 * 400).reshape(400, 400) % 97, np.full((400, 400), 5)]).astype("float32")
    values[:, 190:200, 100:120] = np.nan
    first = write(tmp_path / "a.tif", values, from_origin(826500, 998400, 15, 15), "EPSG:32617", np.nan)
    second = write(tmp_path / "b.tif", np.full((2, 1200, 1200), 300.0, "float32"), from_origin(163005, 1005000, 15, 15), "EPSG:32618", np.nan)
    monkeypatch.setattr(gem15, "_tiles", lambda box, file: [first, second])
    monkeypatch.setitem(gem15.BANDS, "dtm", ("dtm", 1))
    with rasterio.open(gem15.download((-78.02, 8.99, -77.99, 9.01), tmp_path)) as src, rasterio.open(first) as a:
        assert src.crs.to_epsg() == 32617 and src.count == 1 and src.nodata == window.NODATA and src.res == (15, 15)
        data = src.read(1)
        assert np.isin(data, [*range(97), 300, window.NODATA]).all() and (data == 300).any()
        x, y = 829500 + 7.5, 996000 - 7.5
        assert next(src.sample([(x, y)]))[0] == next(a.sample([(x, y)]))[0]
    with pytest.raises(ValueError):
        gem15.download(BOX, tmp_path, band="nope")


def test_load_dispatch(monkeypatch, tmp_path):
    calls = []
    for module in (terrain.copernicus_dem, terrain.fabdem, terrain.gedtm30, terrain.gem15):
        monkeypatch.setattr(module, "download", lambda box, cache_dir, refresh, band="dtm": calls.append(box) or tmp_path)
    for name in terrain.PUBLIC_MODELS:
        assert terrain.load((0.0, 0.0, 1.0, 2.0), tmp_path, source=name, margin=0.5) == tmp_path
    assert calls == [(-0.5, -1.0, 1.5, 3.0)] * 5
    assert terrain.DEFAULT_MODEL == "COP30"
    with pytest.raises(ValueError):
        terrain.load((0.0, 0.0, 1.0, 1.0), tmp_path, source="nope")


@pytest.mark.network
@pytest.mark.parametrize("load", [terrain.copernicus_dem.download, terrain.fabdem.download,
                                  terrain.gedtm30.download, terrain.gem15.download])
def test_live(load, tmp_path):
    with rasterio.open(load(BOX, tmp_path)) as src:
        assert src.read(1, masked=True).count() > 0
