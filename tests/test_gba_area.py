"""Reading an area of GlobalBuildingAtlas from a GeoParquet tile."""
import geopandas as gpd
import pytest
from shapely.geometry import box

from pygeofeatures.buildings.worldwide.gba import area


def test_read_area(tmp_path, monkeypatch):
    b = gpd.GeoDataFrame({"source": ["osm", "ms", "ms"], "id": ["1", "2", "3"], "region": ["X"] * 3, "height": [8.0, 0.0, 5.0], "var": [1.0, 1.0, 1.0]},
                         geometry=[box(1, 1, 1.001, 1.001), box(1.002, 1, 1.003, 1.001), box(2, 2, 2.001, 2.001)], crs=4326)
    b.to_parquet(tmp_path / "tile.parquet")
    monkeypatch.setattr(area, "URL", str(tmp_path / "tile.parquet"))
    try:
        out = area.read_area(gpd.GeoDataFrame(geometry=[box(0.999, 0.999, 1.01, 1.01)], crs=4326), cache_dir=tmp_path)
    except Exception as exc:  # noqa: BLE001
        if "INSTALL" in str(exc) or "download extension" in str(exc):
            pytest.skip("DuckDB extensions not available")
        raise
    assert out["id"].tolist() == ["1", "2"]
    assert out["height"].isna().tolist() == [False, True]
    assert out["footprint_m2"].iloc[0] == pytest.approx(12300, rel=0.01)
