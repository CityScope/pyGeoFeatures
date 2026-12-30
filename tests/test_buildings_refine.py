import json

import geopandas as gpd
import numpy as np
import polars as pl
import pytest
import shapely
from shapely.affinity import translate
from shapely.geometry import LineString, box

from pygeofeatures import overture
from pygeofeatures.buildings import (GapRule, OwnLayer, areas, combined, gap_areas, load_buildings_by_priority, load_footprints, non_building_areas, own_layer,
                                     list_sources, unique_ids)

CRS = 32619   # metres
X, Y = 330000.0, 4690000.0


def frame(boxes, **columns):
    return gpd.GeoDataFrame(columns, geometry=[translate(box(*b), X, Y) for b in boxes], crs=CRS).to_crs(4326)


def square(x, y=0):
    return (x, y, x + 10, y + 10)


AOI = frame([(-50, -50, 900, 900)])


def reader(tables):
    def read(source, aoi, cache_dir):
        return tables.get(source, frame([], height_m=[], floors_above=[]))

    return read


def no_areas(*args, **kwargs):
    raise AssertionError("areas must not be read")


def table(boxes, height=None):
    return frame(boxes, height_m=height or [np.nan] * len(boxes), floors_above=[np.nan] * len(boxes))


def test_own_layer_takes_the_schema_and_keeps_unknowns_null(tmp_path):
    mine = frame([square(0), square(2000)], height_m=[7.0, 8.0], other=["a", "b"])
    mine.to_file(tmp_path / "mine.gpkg")
    for data in (mine, tmp_path / "mine.gpkg"):
        out = own_layer(data, "survey", AOI)
        assert len(out) == 1 and out["source"].iloc[0] == "survey" and out["building_id"].iloc[0] == "survey/0"
        assert out["height_m"].iloc[0] == 7 and out["footprint_m2"].iloc[0] == pytest.approx(100, rel=0.01)
        assert out[["floors_above", "year_built", "country"]].isna().all().all() and "other" not in out
    with pytest.raises(ValueError, match="coordinate"):
        own_layer(gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)]), "survey")


def test_given_floor_area_and_id_are_kept(monkeypatch):
    monkeypatch.setattr(combined, "_read", reader({"osm": table([square(0)], [9.0])}))
    mine = frame([square(0)], building_id=["A1"], built_area_m2=[555.0])
    b = load_buildings_by_priority(AOI, sources=["osm"], own={"survey": mine})
    assert b["building_id"].tolist() == ["A1"] and b["built_area_m2"].tolist() == [555] and b["height_m"].tolist() == [9]


def test_own_layer_is_first_or_where_it_is_named(monkeypatch):
    monkeypatch.setattr(combined, "_read", reader({"overture": table([square(0)], [20.0]), "osm": table([square(0), square(40)], [30.0, 31.0])}))
    mine = {"survey": frame([square(0)], height_m=[10.0])}
    first = load_buildings_by_priority(AOI, country="ZZZ", sources=["overture", "osm"], own=mine)
    assert list(first["source"]) == ["survey", "osm"] and list(first["height_source"]) == ["survey", "osm"]
    middle = load_buildings_by_priority(AOI, sources=["overture", "survey", "osm"], own=mine)
    assert list(middle["source"]) == ["overture", "osm"] and middle["height_source"].iloc[0] == "overture"
    before_osm = load_buildings_by_priority(AOI, sources=["gba", "survey", "osm"], own=mine)
    assert before_osm["height_source"].iloc[0] == "survey"
    monkeypatch.setattr(combined, "_country_of", lambda *a: None)
    assert list(load_footprints(AOI, own=mine)["source"]) == ["survey", "osm"]


def test_bad_options_fail_before_any_download(monkeypatch):
    monkeypatch.setattr(combined, "_read", no_areas)
    for options in ({"own": {"osm": frame([square(0)])}}, {"gaps": True}, {"veto": ["lawn"]}, {"veto": True, "veto_overlap": 2}):
        with pytest.raises(ValueError):
            load_footprints(AOI, sources=["osm"], **options)
    with pytest.raises(ValueError):
        GapRule(cell_m=0)


def test_gap_cells_need_clearly_more_buildings():
    crowd = [square(x) for x in (0, 20, 40, 60)]
    others = table(crowd + [square(x, 600) for x in (0, 20)])
    cells = gap_areas(table([square(0)]), others, GapRule(cell_m=500))
    assert cells[["own_count", "other_count"]].to_numpy().tolist() == [[1, 4]]
    assert len(gap_areas(table(crowd[:2]), others, GapRule(cell_m=500))) == 0


def test_gaps_limit_the_sources_below_the_own_layer(monkeypatch):
    others = [square(x) for x in (20, 40, 60, 80)] + [square(700, 700)]
    monkeypatch.setattr(combined, "_read", reader({"osm": table(others)}))
    monkeypatch.setattr(areas, "non_building_areas", no_areas)
    mine = {"survey": frame([square(0), square(400, 400)])}
    assert len(load_footprints(AOI, sources=["osm"], own=mine)) == 7
    b = load_footprints(AOI, sources=["osm"], own=mine, gaps=True)
    report = b.attrs["sources"]
    assert len(b) == 6 and report["osm"] == {"read": 5, "added": 4, "outside_gaps": 1}
    assert report["survey"]["gap_cells"] == 1 and len(report["survey"]["gap_areas"][0]) == 4


def test_veto_drops_only_worse_footprints_on_areas_of_better_sources(monkeypatch):
    tables = {"overture": table([square(0)]), "osm": table([square(100), square(200), square(300)], [3.0, 4.0, 5.0])}
    monkeypatch.setattr(combined, "_read", reader(tables))
    water = frame([(-5, -5, 15, 15), (99, -5, 107, 15), (103, -5, 120, 15), (200, 0, 204, 10)])
    asked = []

    def mapped(source, aoi, types, cache_dir):
        asked.append((source, types))
        return water

    monkeypatch.setattr("pygeofeatures.buildings.refine.non_building_areas", mapped)
    b = load_footprints(AOI, sources=["overture", "osm"], veto=["water"])
    assert asked == [("overture", ["water"])] and len(b) == 3   # overture footprint on water stays; osm one is covered (overlapping areas once)
    assert b.attrs["sources"]["osm"] == {"read": 3, "added": 2, "vetoed": 1}
    assert len(load_footprints(AOI, sources=["overture", "osm"], veto=True, veto_overlap=0.3)) == 2
    asked.clear()
    assert len(load_footprints(AOI, sources=["overture", "osm"])) == 4 and not asked


def test_failing_areas_keep_the_footprints(monkeypatch):
    monkeypatch.setattr(combined, "_read", reader({"osm": table([square(0)])}))

    def down(*args):
        raise OSError("down")

    monkeypatch.setattr("pygeofeatures.buildings.refine.non_building_areas", down)
    b = load_footprints(AOI, sources=["overture", "osm"], veto=True)
    assert len(b) == 1 and "down" in b.attrs["sources"]["overture"]["areas_error"]


def line(x0, y0, x1, y1):
    return gpd.GeoSeries([translate(LineString([(x0, y0), (x1, y1)]), X, Y)], crs=CRS).to_crs(4326).iloc[0]


def test_overture_areas(monkeypatch):
    polygons = frame([square(0), square(20)], subtype=["park", "developed"], **{"class": ["park", "residential"]})
    segments = gpd.GeoDataFrame({"subtype": ["road"], "class": ["primary"], "subclass": [None], "rail_flags": [None],
                                 "road_flags": [[{"values": ["is_tunnel"], "between": [0.5, 1.0]}]]}, geometry=[line(0, 100, 200, 100)], crs=4326)
    empty = gpd.GeoDataFrame({"subtype": [], "class": []}, geometry=[], crs=4326)
    monkeypatch.setattr(overture, "load", lambda kind, *a, **k: {"land_use": polygons, "segment": segments}.get(kind, empty))
    out = non_building_areas("overture", AOI, ["park", "road"])
    assert list(out["area_type"]) == ["park", "road"]
    assert out.to_crs(CRS).area.tolist() == pytest.approx([100, 900], rel=0.01)


def test_osm_areas(monkeypatch):
    features = [({"amenity": "parking"}, frame([square(0)]).geometry.iloc[0]),
                ({"amenity": "parking", "building": "yes"}, frame([square(20)]).geometry.iloc[0]),
                ({"highway": "residential", "width": "10"}, line(0, 100, 100, 100)),
                ({"highway": "residential", "tunnel": "yes"}, line(0, 200, 100, 200))]

    def load(groups, aoi, elements):
        found = [(t, g) for t, g in features if any(t.get(k) in v for group in groups for k, v in group.items())]
        return pl.DataFrame({"tags": [json.dumps(t) for t, _ in found], "geometry": [shapely.to_wkb(g) for _, g in found]})

    monkeypatch.setattr(areas, "load_features", load)
    out = non_building_areas("osm", AOI, ["parking", "road"])
    assert list(out["area_type"]) == ["parking", "road"]
    assert out.to_crs(CRS).area.tolist() == pytest.approx([100, 1000], rel=0.01)
    with pytest.raises(ValueError):
        non_building_areas("gba", AOI)


def test_own_columns_are_mapped_and_kept_on_request(monkeypatch):
    mine = frame([square(0)], ref=["K7"], alto=["12"], height_m=[99.0], note=["x"])
    layer = OwnLayer(mine, columns={"alto": "height_m"}, id_column="ref", keep_columns=True)
    monkeypatch.setattr(combined, "_read", reader({"osm": table([square(40)])}))
    b = load_footprints(AOI, sources=["osm"], own={"survey": layer})
    assert b["building_id"].iloc[0] == "K7" and b["height_m"].iloc[0] == 12
    assert b["note"].iloc[0] == "x" and b["note"].isna().iloc[1]
    assert "note" not in own_layer(mine, "survey")
    for bad in ({"columns": {"no": "height_m"}}, {"columns": {"note": "colour"}}):
        with pytest.raises(ValueError):
            own_layer(mine, "survey", **bad)


def test_unique_ids_do_not_depend_on_the_row_order():
    t = frame([square(0), square(20), square(40)], source=["osm"] * 3, building_id=["a", "a", None])
    ids = unique_ids(t)
    assert ids.is_unique and sorted(ids[:2]) == ["osm/a", "osm/a_2"] and ids[2].startswith("osm/")
    assert unique_ids(t.iloc[::-1]).to_dict() == ids.to_dict()


def test_list_sources_reads_the_schemas():
    s = list_sources().set_index("source")
    assert s.loc["osm", "license"].startswith("ODbL") and s.loc["osm", "default"] and s.loc["es_catastro", "countries"] == ["ESP"]
    assert not s.loc["us_nsi", "default"] and s["citation"].isna().all() and "eu_overture" not in s.index
