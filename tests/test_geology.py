import geopandas as gpd
import mercantile
import numpy as np
import pytest
from shapely.geometry import LineString, box

from pygeofeatures import geology
from pygeofeatures.geology.faults import read_faults, table
from pygeofeatures.geology.faults.worldwide import gem, slab2
from pygeofeatures.geology.units.worldwide.macrostrat import loader as macrostrat


def _lines(lats, **columns):
    return gpd.GeoDataFrame(columns, geometry=[LineString([(0.0, y), (0.1, y)]) for y in lats], crs=4326)


def test_parse_triple_keeps_missing_parts():
    assert table.parse_triple("(1.5,0.5,2.5)") == (1.5, 0.5, 2.5)
    best, low, high = table.parse_triple("(38,,)")
    assert best == 38 and np.isnan(low) and np.isnan(high)
    assert all(np.isnan(v) for v in table.parse_triple(None))


def test_standardize_fills_nothing():
    raw = _lines([0.0, 0.01], name=["a", None], slip_type=["Sinistral-Normal", None], average_dip=["(60,50,70)", None], dip_dir=["NE", None])
    out = table.standardize(raw, {"fault_name": "name", "slip_sense": "slip_type", "dip_deg": "average_dip", "dip_direction_deg": "dip_dir"}, "x")
    first, second = out.iloc[0], out.iloc[1]
    assert first["slip_sense"] == "sinistral-normal" and first["dip_deg_max"] == 70 and first["dip_direction_deg"] == 45
    assert second["slip_sense"] is None and second["fault_name"] is None
    assert np.isnan(second["dip_deg"]) and np.isnan(first["rake_deg"]) and np.isnan(first["upper_depth_km"])
    assert first["average_dip"] == "(60,50,70)"
    with pytest.raises(ValueError):
        table.standardize(raw, {"dip_deg": "nope"}, "x")


def test_read_faults_and_gem_from_cache(tmp_path):
    folder = tmp_path / "geology" / "gem_faults"
    folder.mkdir(parents=True)
    path = folder / gem.URL.rsplit("/", 1)[-1]
    _lines([0.0, 5.0], name=["near", "far"], net_slip_rate=["(2,1,3)", None]).to_file(path, driver="GeoJSON")
    out = gem.load((-1, -1, 1, 1), tmp_path)
    assert out["fault_name"].tolist() == ["near"] and out["fault_id"].tolist() == ["gem/0"]
    assert out["net_slip_rate_mm_yr_min"].tolist() == [1.0]
    mine = read_faults(path, {"fault_name": "name"}, aoi=(-1, -1, 1, 1))
    assert mine["source"].tolist() == ["local"]


def test_load_faults_adds_only_what_the_better_source_lacks():
    local = table.standardize(_lines([0.0]), {}, "local")
    other = table.standardize(_lines([0.004, 0.05]), {}, "gem")   # 440 m and 5.5 km away
    out = geology.load_faults((0, 0, 1, 1), {"local": local, "gem": other})
    assert out["source"].tolist() == ["local", "gem"]
    assert len(geology.load_faults((0, 0, 1, 1), {"local": local, "gem": other}, buffer_m=100)) == 3
    placed = geology.load_faults((0, 0, 1, 1), {"gem": other}, own={"local": local})
    assert placed["source"].tolist() == ["local", "gem"]
    with pytest.raises(ValueError):
        geology.load_faults((0, 0, 1, 1), ["nope"])


def test_slab_clip_shifts_longitudes(tmp_path):
    from rasterio.transform import from_origin

    from pygeofeatures.clients.raster import write

    folder = tmp_path / "geology" / "slab2"
    for code, value in (("dep", -100.0), ("dip", 30.0), ("str", 200.0)):
        write(folder / f"cam_slab2_{code}_01.01.18.grd", np.full((1, 20, 20), value, "float32"), from_origin(275.0, 10.0, 0.1, 0.1), "EPSG:4326", np.nan)
    out = slab2.download((-84.5, 8.5, -84.0, 9.0), tmp_path, region="cam")
    import rasterio

    with rasterio.open(out) as src:
        assert src.bounds.left == pytest.approx(-84.5) and src.descriptions == ("depth_km", "dip_deg", "strike_deg")
        assert np.unique(src.read(1)).tolist() == [100.0]
    with pytest.raises(ValueError):
        slab2.download((0, 80, 1, 81), tmp_path)


def test_units_readers(tmp_path):
    path = tmp_path / "map.geojson"
    gpd.GeoDataFrame({"unit": ["a"]}, geometry=[box(0, 0, 2, 2)], crs=4326).to_file(path, driver="GeoJSON")
    out = geology.units.read(path, aoi=(0, 0, 1, 1), mapping={"name": "unit"})
    assert out["name"].tolist() == ["a"] and out.total_bounds.tolist() == [0, 0, 1, 1]


def test_macrostrat_joins_tiles(monkeypatch, tmp_path):
    def fake(tile, folder):
        b = mercantile.xy_bounds(tile)
        return gpd.GeoDataFrame({"map_id": [7], "name": ["granite"]}, geometry=[box(*b)], crs=3857)

    monkeypatch.setattr(macrostrat, "_read", fake)
    out = macrostrat.load((-0.2, -0.1, 0.2, 0.1), tmp_path, zoom=8)
    assert out["map_id"].tolist() == [7]
    np.testing.assert_allclose(out.total_bounds, [-0.2, -0.1, 0.2, 0.1], atol=1e-6)
    with pytest.raises(ValueError):
        macrostrat.load((-20, -20, 20, 20), tmp_path, zoom=10)
