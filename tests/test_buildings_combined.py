import geopandas as gpd
import numpy as np
import pytest
from shapely.affinity import translate
from shapely.geometry import box

from pygeofeatures.buildings import combined, complete_heights, load_buildings_by_priority, load_footprints, remove_overlaps

CRS = 32619   # metres
X, Y = 330000.0, 4690000.0
NAN = np.nan


@pytest.fixture(autouse=True)
def no_gem15(monkeypatch):
    monkeypatch.setattr(combined, "gem15_heights", lambda footprints, cache_dir: np.full(len(footprints), NAN))


def frame(boxes, height=None, floors=None):
    n = len(boxes)
    return gpd.GeoDataFrame({"height_m": height or [NAN] * n, "floors_above": floors or [NAN] * n},
                            geometry=[translate(box(*b), X, Y) for b in boxes], crs=CRS).to_crs(4326)


def square(i):
    """The i-th of a row of 10 m squares 20 m apart."""
    return (30 * i, 0, 30 * i + 10, 10)


def test_later_overlapping_footprints_are_deleted():
    t = frame([(0, 0, 10, 10), (5, 0, 15, 10), (12, 0, 20, 10), (20, 0, 30, 10)]).to_crs(CRS)
    # the second overlaps the first; the third only overlaps the deleted second; the fourth touches
    assert [g.bounds[0] - X for g in remove_overlaps(t).geometry] == pytest.approx([0, 12, 20], abs=1e-6)


def test_height_order():
    footprints = frame([square(i) for i in range(10)])
    values = {
        #                0    1    2    3    4    5    6    7    8    9
        "es_catastro": ([10, NAN, NAN, NAN, NAN, NAN, NAN, NAN, NAN, NAN], [2, 2, NAN, NAN, NAN, NAN, NAN, NAN, NAN, NAN]),
        "overture": ([20, 20, 21, NAN, NAN, NAN, NAN, NAN, NAN, NAN], [NAN, NAN, 3, 3, 3, NAN, NAN, NAN, NAN, NAN]),
        "osm": ([30, 30, 30, 31, NAN, NAN, NAN, NAN, NAN, NAN], [NAN, NAN, NAN, 4, 4, 4, NAN, NAN, NAN, NAN]),
        "gba": ([40, 40, 40, 40, 40, 40, 40, 41, NAN, NAN], None),
        "gem15": ([60, 60, 60, 60, 60, 60, 61, NAN, NAN, NAN], None),
        "microsoft": ([50, 50, 50, 50, 50, 50, 50, 50, 51, NAN], None),
    }
    sources = {k: frame([square(i) for i in range(10)], h, f) for k, (h, f) in values.items()}
    b = complete_heights(footprints, sources)
    assert b["height_m"].tolist()[:9] == [10, 6, 21, 31, 9, 12, 61, 41, 51] and np.isnan(b["height_m"].iloc[9])
    assert list(b["height_source"])[:9] == ["es_catastro", "es_catastro", "overture", "osm", "overture", "osm", "gem15", "gba", "microsoft"]
    assert list(b["height_method"])[:9] == ["height", "floors", "height", "height", "floors", "floors", "height", "height", "height"]
    assert b[["height_source", "height_method", "floors_source"]].iloc[9].isna().all()
    assert list(b["floors_source"])[:6] == ["es_catastro", "es_catastro", "overture", "overture", "overture", "osm"]
    assert b["floors_above"].isna().tolist() == [False] * 6 + [True] * 4
    assert b["floor_height_m"].notna().tolist() == [False, True, False, False, True, True] + [False] * 4


def test_gem15_is_solved_with_the_margin_and_goes_before_gba(monkeypatch):
    tables = {"overture": frame([(0, 0, 10, 10), (-40, 0, -30, 10)]), "osm": frame([]), "gba": frame([(0, 0, 10, 10)], [8.0]), "microsoft": frame([])}
    asked = []
    monkeypatch.setattr(combined, "_read", lambda s, a, c: tables[s])
    monkeypatch.setattr(combined, "gem15_heights", lambda f, c: asked.append(len(f)) or np.full(len(f), 20.0))
    aoi = frame([(-10, -10, 100, 20)])
    b = load_buildings_by_priority(aoi, country="ZZZ", keep_source_values=True)
    assert asked == [2] and b["height_m"].tolist() == [20] and list(b["height_source"]) == ["gem15"]
    assert b[["gem15_height_m", "gba_height_m"]].iloc[0].tolist() == [20, 8]
    b = load_buildings_by_priority(aoi, country="ZZZ", sources=["overture", "gba"])
    assert asked == [2] and list(b["height_source"]) == ["gba"]

    def down(footprints, cache_dir):
        raise OSError("down")

    monkeypatch.setattr(combined, "gem15_heights", down)
    b = load_buildings_by_priority(aoi, country="ZZZ")
    assert list(b["height_source"]) == ["gba"] and "down" in b.attrs["sources"]["gem15"]["error"]


@pytest.mark.parametrize("n, expected", [(50, 9.0), (51, 12.0)])
def test_floor_height_is_measured_only_above_min_buildings(n, expected):
    squares = [square(i) for i in range(n + 1)]
    cadaster = frame(squares, [8.0] * n + [NAN], [2.0] * n + [3.0])   # F = 4 m
    b = complete_heights(frame(squares), {"es_catastro": cadaster})
    assert b["height_m"].iloc[-1] == expected
    assert b.attrs["floor_height"]["cadaster"] == {"floor_height_m": expected / 3, "buildings": n, "measured": n > 50}


def test_floor_height_grows_with_the_sources_and_skips_impossible_pairs():
    squares = [square(i) for i in range(5)]
    cadaster = frame(squares, [8, 30, NAN, NAN, NAN], [2, 2, NAN, NAN, 1])   # 4 m, 15 m (impossible)
    overture = frame(squares, [NAN, NAN, 5, NAN, NAN], [NAN, NAN, 2, 2, NAN])   # 2.5 m
    b = complete_heights(frame(squares), {"es_catastro": cadaster, "overture": overture}, min_buildings=1)
    assert b.attrs["floor_height"]["cadaster"]["floor_height_m"] == 3.0   # one pair only
    assert b.attrs["floor_height"]["overture"] == {"floor_height_m": 3.25, "buildings": 2, "measured": True}
    assert b["height_m"].tolist() == [8, 30, 5, 6.5, 3.0]


def test_match_needs_half_of_the_smaller_footprint():
    footprints = frame([(0, 0, 10, 10), (100, 0, 110, 10)])
    osm = frame([(6, 0, 16, 10), (105, 0, 115, 10)], [7.0, 9.0])   # 40 % and 50 %
    b = complete_heights(footprints, {"osm": osm})
    assert np.isnan(b["height_m"].iloc[0]) and b["height_m"].iloc[1] == 9


def test_built_area_follows_the_new_floors():
    footprints = frame([square(0), square(1)])
    footprints["footprint_m2"], footprints["built_area_m2"] = 100.0, [100.0, 700.0]
    footprints["built_area_method"] = ["footprint_only", "official"]
    b = complete_heights(footprints, {"osm": frame([square(0), square(1)], floors=[4.0, 4.0])})
    assert b["built_area_m2"].tolist() == [400, 700] and list(b["built_area_method"]) == ["floors_x_footprint", "official"]


def test_footprints_by_priority_and_heights(monkeypatch):
    tables = {"overture": frame([(0, 0, 10, 10)]), "osm": frame([(0, 0, 10, 10), (13, 0, 20, 10), (40, 0, 50, 10)], [5.0, 6.0, 7.0]),
              "gba": frame([(56, 0, 60, 10)], [8.0])}
    calls = []

    def read(source, aoi, cache_dir):
        calls.append(source)
        if source == "microsoft":
            raise OSError("down")
        return tables[source]

    monkeypatch.setattr(combined, "_read", read)
    aoi = frame([(-10, -10, 100, 20)])
    b = load_footprints(aoi, country="ZZZ")
    assert list(b["source"]) == ["overture", "osm", "gba"]   # 3 m from a better one is refused
    assert "down" in b.attrs["sources"]["microsoft"]["error"]
    calls.clear()
    b = load_buildings_by_priority(aoi, country="ZZZ")
    assert calls == ["overture", "osm", "gba", "microsoft"]
    assert b["height_m"].tolist() == [5, 7, 8] and list(b["height_source"]) == ["osm", "osm", "gba"]


def test_country_found_from_the_area_selects_the_cadaster(monkeypatch):
    calls = []
    monkeypatch.setattr("geohierarchy.geocoding.get_country_region", lambda *a, **k: "ESP")
    monkeypatch.setattr(combined, "_read", lambda s, a, c: calls.append(s) or frame([]))
    aoi = gpd.GeoDataFrame(geometry=[box(-3.71, 40.41, -3.70, 40.42)], crs=4326)
    b = load_footprints(aoi)
    assert calls == ["es_catastro", "overture", "osm", "gba", "microsoft"] and len(b) == 0 and "source" in b
    with pytest.raises(ValueError):
        load_footprints(aoi, sources=["nope"])


def test_edge_building_is_not_replaced_by_its_copy_in_a_worse_source(monkeypatch):
    tables = {"overture": frame([(-30, 0, 10, 10), (50, 0, 60, 10)]), "osm": frame([]),
              "gba": frame([(-5, 0, 10, 10)]), "microsoft": frame([])}   # the copy has its point inside, the better one has not
    asked = []
    monkeypatch.setattr(combined, "_read", lambda s, a, c: asked.append(a) or tables[s])
    aoi = frame([(0, -10, 100, 20)])
    b = load_footprints(aoi, country="ZZZ")
    assert list(b["source"]) == ["overture"]
    assert b.attrs["sources"]["overture"]["added"] == 1 and b.attrs["sources"]["gba"] == {"read": 1, "added": 0}
    assert asked[0].to_crs(aoi.estimate_utm_crs()).area.iloc[0] > 10 * aoi.to_crs(aoi.estimate_utm_crs()).area.iloc[0]


def test_a_small_piece_gives_no_height_to_a_large_building():
    b = complete_heights(frame([(0, 0, 100, 10)]), {"gba": frame([(0, 0, 10, 10), (0, 0, 60, 10)], [49.0, 12.0])})
    assert b["height_m"].tolist() == [12.0]   # 60 % of the building, not the piece
    assert complete_heights(frame([(0, 0, 100, 10)]), {"gba": frame([(0, 0, 10, 10)], [49.0])})["height_m"].isna().all()


def test_a_sliver_does_not_delete_the_building_it_touches(monkeypatch):
    tables = {"overture": frame([]), "osm": frame([]), "microsoft": frame([]),
              "gba": frame([(29, 0, 32, 10), (0, 0, 30, 10)], [3.0, 12.0])}
    monkeypatch.setattr(combined, "_read", lambda s, a, c: tables[s])
    b = load_buildings_by_priority(frame([(-10, -10, 100, 20)]), country="ZZZ")
    assert b["height_m"].tolist() == [12.0]


def test_values_of_every_source(monkeypatch):
    cadaster = frame([(0, 0, 10, 10)], [8.0], [2.0]).assign(year_built=1970)
    tables = {"es_catastro": cadaster, "overture": frame([(0, 0, 10, 10)]), "osm": frame([(0, 0, 10, 10)], [9.0]), "gba": frame([])}
    monkeypatch.setattr(combined, "_read", lambda s, a, c: tables[s])
    monkeypatch.setattr(combined, "covers", lambda s, a: True)
    b = load_footprints(frame([(-10, -10, 100, 20)]), country="ESP", sources=["overture", "es_catastro", "osm", "gba"], keep_source_values=True)
    assert b[["es_catastro_height_m", "es_catastro_floors_above", "es_catastro_year_built", "osm_height_m"]].iloc[0].tolist() == [8, 2, 1970, 9]
    assert "gba_height_m" not in b and "overture_height_m" not in b


def test_source_heights_on_your_footprints(monkeypatch):
    footprints = frame([square(0), square(1), square(2)])
    monkeypatch.setattr(combined, "_read", lambda source, area, cache_dir: frame([square(0), (30, 0, 33, 10)], [8.0, 9.0]))
    assert combined.source_heights(footprints, "gba").tolist() == pytest.approx([8.0, NAN, NAN], nan_ok=True)
    monkeypatch.setattr(combined, "gem15_heights", lambda f, cache_dir: np.arange(3.0))
    assert combined.source_heights(footprints, "gem15").tolist() == [0, 1, 2]
    with pytest.raises(ValueError, match="unknown"):
        combined.source_heights(footprints, "nothing")


def test_ghsl_height_is_read_only_when_named_and_goes_last(monkeypatch, tmp_path):
    from rasterio.transform import from_origin

    from pygeofeatures.buildings.worldwide import ghsl_height
    from pygeofeatures.clients.raster import write

    footprints = frame([square(0), square(1), (3000, 0, 3010, 10)])
    west, _, _, north = footprints.total_bounds
    cells = np.array([[[7.5, 0.0]]], "float32")   # the third building is in a cell without buildings
    raster = write(tmp_path / "cells.tif", cells, from_origin(west - 0.001, north + 0.01, 0.02, 0.02), "EPSG:4326", -1)
    monkeypatch.setattr(ghsl_height.loader, "download", lambda aoi, cache_dir=None: raster)
    assert ghsl_height.heights(footprints[:2]).tolist() == [7.5, 7.5]

    monkeypatch.setattr(ghsl_height, "heights", lambda f, cache_dir=None: np.full(len(f), 7.5))
    tables = {"overture": footprints, "gba": frame([square(0)], [9.0])}
    monkeypatch.setattr(combined, "_read", lambda source, area, cache_dir: tables[source])
    area = frame([(-10, -10, 100, 20)])
    assert load_buildings_by_priority(area, country="ZZZ", sources=["overture", "gba"])["height_m"].isna().tolist() == [False, True]
    b = load_buildings_by_priority(area, country="ZZZ", sources=["ghsl", "overture", "gba"])
    assert b["height_source"].tolist() == ["gba", "ghsl"] and b["height_m"].tolist() == [9.0, 7.5]
