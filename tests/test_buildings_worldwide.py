import gzip
import json

import geopandas as gpd
import numpy as np
import polars as pl
import pytest
import shapely
from shapely.geometry import box, mapping

from pygeofeatures.buildings.worldwide import microsoft, osm, overture
from pygeofeatures.buildings.worldwide.gba import loader as gba_loader

SQUARE = box(-71.0950, 42.3620, -71.0948, 42.3622)
AOI = gpd.GeoDataFrame(geometry=[box(-71.096, 42.361, -71.094, 42.363)], crs=4326)


def test_height_count_and_year_tags():
    heights = [osm.parse_height(t) for t in ("12", "12 m", "12,5", "40 ft", "10'6\"")]
    assert heights == pytest.approx([12, 12, 12.5, 12.192, 3.2004])
    assert all(np.isnan(osm.parse_height(t)) for t in (None, "", "-1", "0", "tall", "12-15"))
    assert osm.parse_count("3") == 3 and osm.parse_count("0", zero=True) == 0
    assert np.isnan(osm.parse_count("0")) and np.isnan(osm.parse_count("2;3"))
    assert osm.parse_year("1925-04") == 1925 and np.isnan(osm.parse_year("~1900")) and np.isnan(osm.parse_year("C19"))


def test_osm_unified():
    tags = [{"building": "apartments", "height": "40 ft", "building:levels": "4", "start_date": "1925"}, {"building": "yes"}, {"building": "no"}]
    features = pl.DataFrame({"osm_type": ["way"] * 3, "osm_id": [1, 2, 3], "tags": [json.dumps(t) for t in tags], "geometry": [shapely.to_wkb(SQUARE)] * 3})
    b = osm.to_unified(features)
    assert list(b["building_id"]) == ["way/1", "way/2"] and list(b["use_class"]) == ["residential", "unknown"]
    assert b["height_m"].iloc[0] == pytest.approx(12.192) and b["floors_above"].iloc[0] == 4 and b["year_built"].iloc[0] == 1925
    assert b[["height_m", "floors_above", "year_built"]].iloc[1].isna().all()
    assert len(osm.to_unified(features.clear())) == 0


def test_overture_unified():
    b = gpd.GeoDataFrame({"id": ["a", "b"], "height": [9.0, None], "num_floors": [3, None], "num_floors_underground": [None, None],
                          "subtype": ["commercial", None], "class": ["office", None], "sources": [[{"dataset": "OpenStreetMap"}], None]},
                         geometry=[SQUARE, SQUARE], crs=4326)
    u = overture.to_unified(b)
    assert list(u["use_class"]) == ["office", "unknown"] and u["height_m"].isna().tolist() == [False, True]
    assert u["source_dataset"].iloc[0] == "OpenStreetMap" and u["source_dataset"].isna().tolist() == [False, True]


def test_microsoft_tiles(tmp_path, monkeypatch):
    lines = [{"geometry": mapping(g), "properties": {"height": h}} for g, h in ((SQUARE, 7.5), (SQUARE, -1), (box(10, 10, 11, 11), 3))]
    tile = tmp_path / "tile.csv.gz"
    with gzip.open(tile, "wt", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(x) for x in lines))
    key = microsoft.quadkeys(AOI)
    assert key == ["030233212"]
    links = tmp_path / "links.csv"
    links.write_text(f"Location,QuadKey,Url\nX,{int(key[0])},https://example.invalid/a\nX,111111111,https://example.invalid/b\n")
    asked = []

    def fetch(url, file):
        asked.append(url)
        return links if url.endswith("dataset-links.csv") else tile

    monkeypatch.setattr("pygeofeatures.buildings.worldwide.microsoft.loader._fetch", fetch)
    b = microsoft.load(AOI, cache_dir=tmp_path)
    assert len(asked) == 2 and len(b) == 2 and b["height_m"].iloc[0] == 7.5 and np.isnan(b["height_m"].iloc[1])
    assert b["floors_above"].isna().all()


def test_gba_without_filled_heights(monkeypatch):
    raw = gpd.GeoDataFrame({"source": ["osm", "ms"], "id": [1, 2], "region": ["a", "a"], "height": [8.0, np.nan], "footprint_m2": [100.0, 100.0]},
                           geometry=[SQUARE, SQUARE], crs=4326)
    monkeypatch.setattr("pygeofeatures.buildings.worldwide.gba.load_buildings", lambda *a, **k: raw)
    assert gba_loader.load(AOI, fill=False)["height_m"].isna().tolist() == [False, True]
    assert gba_loader.load(AOI)["height_m"].tolist() == [8, 8]


@pytest.mark.network
def test_overture_and_microsoft_live(tmp_path):
    area = gpd.GeoDataFrame(geometry=[box(-71.093, 42.3630, -71.092, 42.3637)], crs=4326)
    for source in (overture, microsoft):
        b = source.load(area, cache_dir=tmp_path)
        assert len(b) and b.geometry.intersects(area.union_all()).all()
