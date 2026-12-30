"""Mappings of the Overture sources and the combined functions, on small synthetic tables."""
import geopandas as gpd
import pandas as pd
import polars as pl
import pytest
import shapely
from shapely.geometry import LineString, Point, box

from pygeofeatures import overture
from pygeofeatures.overture.catalog import flatten, osm_element

AOI = (0.0, 0.0, 0.01, 0.01)


def frame(columns: dict, geometry: list) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(columns, geometry=geometry, crs=4326)


def empty(columns: tuple) -> gpd.GeoDataFrame:
    return frame({c: pd.Series(dtype=object) for c in columns}, [])


def fake_load(tables: dict):
    base = ("id", "name", "class", "subtype", "subclass", "road_flags", "rail_flags", "record_id", "source_tags", "category", "category_primary",
            "operating_status", "confidence")

    def load(kind, aoi, columns=None, cache_dir=None, release=None):
        t = tables.get(kind, empty(()))
        for c in base:
            if c not in t:
                t[c] = pd.Series([{} if c == "source_tags" else None] * len(t), dtype=object)
        return t

    return load


def test_flatten_and_osm_element():
    t = flatten(frame({"names": [{"primary": "A"}], "sources": [[{"dataset": "OpenStreetMap", "record_id": "w12@3"}]], "source_tags": [[("access", "no")]]}, [Point(0, 0)]))
    assert t.loc[0, "name"] == "A" and t.loc[0, "source_dataset"] == "OpenStreetMap" and t.loc[0, "source_tags"] == {"access": "no"}
    assert osm_element(t.loc[0, "record_id"]) == ("way", 12)
    assert osm_element("abc") == (None, None)


def test_resolve():
    built = {"a": lambda: 1, "b": lambda: 2}
    assert list(overture.resolve(None, built)) == ["a", "b"]
    assert list(overture.resolve(["b"], built)) == ["b"]
    assert overture.resolve({"mine": "t", "a": None}, built) == {"mine": "t", "a": built["a"]}
    with pytest.raises(ValueError):
        overture.resolve(["c"], built)


def test_merged_keeps_detailed_source():
    a = frame({"source": ["osm:start_date"]}, [Point(0, 0)])
    out = overture.merged({"osm": a}, 20, "distance", ["name"])
    assert out["source"].tolist() == ["osm:start_date"] and out["name"].isna().all()


def test_land_use_kinds_and_status():
    from pygeofeatures.landuse import load_landuse
    from pygeofeatures.landuse.worldwide.overture import kind_of

    assert kind_of("water", "ocean", "ocean", {}) == "sea"
    assert kind_of("water", "human_made", "swimming_pool", {}) is None
    assert kind_of("land_use", "park", "park", {"access": "private"}) is None
    assert kind_of("land_use", "protected", "protected", {}, "Biosphere reserve") is None
    assert kind_of("infrastructure", "power", "substation", {}) == "industrial"
    assert kind_of("land", "forest", "wood", {}) == "forest"
    first = frame({"kind": ["protected", "park"]}, [box(0, 0, 0.01, 0.01), box(0, 0, 0.005, 0.01)])
    second = frame({"kind": ["residential"]}, [box(0, 0, 0.01, 0.01)])
    out = load_landuse(AOI, sources={"overture": first, "osm": second})
    homes = out[out["kind"] == "residential"].to_crs(3857).area.sum()
    assert homes == pytest.approx(second.to_crs(3857).area.sum() / 2, rel=0.01)      # the protected area cuts no use
    assert out.attrs["sources"]["overture"] == {"read": 2, "added": 2}


def test_streets(monkeypatch):
    from pygeofeatures.transport.streets import load_streets
    from pygeofeatures.transport.streets.worldwide.overture import load_lines

    t = frame({"subtype": ["road", "road", "road"], "class": ["residential", "residential", "motorway"]},
              [LineString([(0, 0), (0.001, 0), (0.002, 0)]), LineString([(0.001, 0), (0.001, 0.001)]), LineString([(0, 1), (1, 1)])])
    monkeypatch.setattr(overture, "load", fake_load({"segment": t}))
    assert load_lines(AOI)["highway"].tolist() == ["residential", "residential"]
    new = frame({"highway": ["residential", "path"], "name": [None, None]}, [LineString([(0, 0), (0.002, 0)]), LineString([(0.002, 0), (0.002, 0.003)])])
    out = load_streets(AOI, sources={"overture": None, "osm": new})
    assert out["source"].tolist() == ["overture", "overture", "osm"]


def test_tracks_and_roads(monkeypatch):
    from pygeofeatures.transport.railways import load_tracks
    from pygeofeatures.transport.railways.worldwide.overture import load_railways
    from pygeofeatures.transport.roads import load_overture_roads, load_roads

    t = frame({"subtype": ["rail", "road"], "class": ["standard_gauge", "primary"], "subclass": [None, "link"], "record_id": ["w7@1", "w8@1"],
               "rail_flags": [[{"values": ["is_tunnel"], "between": [0.0, 0.5]}], None], "road_flags": [None, None]},
              [LineString([(0, 0), (0.002, 0)]), LineString([(0, 0), (0, 0.002)])])
    monkeypatch.setattr(overture, "load", fake_load({"segment": t}))
    rail = load_railways(AOI)
    assert rail["alignment"].to_list() == ["underground", "overground"] and rail["way_id"].to_list() == [7, 7]
    assert rail["length_m"].sum() == pytest.approx(222.6, abs=1)
    assert load_overture_roads(AOI)["highway"].tolist() == ["primary_link"]
    assert load_tracks(AOI, sources=["overture"])["source"].tolist() == ["overture", "overture"]
    assert load_roads(AOI, sources=["overture"])["source_id"].tolist() == ["way/8"]


def test_stations_and_stops(monkeypatch):
    from pygeofeatures.transport.stations import load_stations, load_stops

    t = frame({"subtype": ["transit", "transit"], "class": ["subway_station", "bus_stop"], "name": ["A", "B"], "record_id": ["n1@1", "n2@1"]}, [Point(0, 0), Point(0.001, 0)])
    monkeypatch.setattr(overture, "load", fake_load({"infrastructure": t}))
    stations = load_stations(AOI, sources=["overture"])
    assert stations["mode"].tolist() == ["metro", "bus"] and stations["source_id"].tolist() == ["node/1", "node/2"]
    other = frame({"osm_id": [9], "mode": ["bus"]}, [Point(0.00101, 0)])
    stops = load_stops(AOI, sources={"overture": None, "osm": other})
    assert stops["osm_id"].tolist() == [1, 2]


def test_places(monkeypatch):
    from pygeofeatures.poi import combined, load_places
    from pygeofeatures.poi.worldwide.overture import category_of, load_pois

    assert category_of("casual_eatery", "bakery") == ("restaurant", "amenity", "restaurant")
    assert category_of("food_and_beverage_store", "grocery_store") == ("grocery", "shop", "supermarket")
    assert category_of("professional_service", "business_consulting") is None
    t = frame({"category": ["library", "library"], "category_primary": ["library", "library"], "operating_status": ["open", "permanently_closed"],
               "confidence": [0.9, 0.9], "name": ["L", "Old"]}, [Point(0, 0), Point(0.001, 0)])
    monkeypatch.setattr(overture, "load", fake_load({"place": t}))
    assert load_pois(["library"], AOI)["amenity"].to_list() == ["library"]
    with pytest.raises(ValueError):
        load_pois(["zoo"], AOI)
    osm = pl.DataFrame({"geometry": [shapely.to_wkb(Point(0.00005, 0)), shapely.to_wkb(Point(0.005, 0))], "osm_type": ["node", "node"], "osm_id": [1, 2],
                        "amenity": ["library", "library"], "name": ["L", "M"]})
    monkeypatch.setattr(combined, "load_pois", lambda *a, **k: osm)
    out = load_places(AOI, categories=["library"])
    assert out["name"].tolist() == ["L", "M"] and out["source"].tolist() == ["overture", "osm"]


def test_green_areas(monkeypatch):
    from pygeofeatures.poi import load_green_areas
    from pygeofeatures.poi.worldwide.overture import green_polygons

    t = frame({"class": ["park", "residential"]}, [box(0, 0, 0.002, 0.002), box(0.003, 0, 0.004, 0.001)])
    monkeypatch.setattr(overture, "load", fake_load({"land_use": t}))
    assert len(green_polygons(AOI)) >= 1
    out = load_green_areas(AOI, sources=["overture"])
    assert len(out) == 1


def test_schools(monkeypatch):
    from pygeofeatures.education import load_overture, load_schools

    grounds = frame({"id": ["g"], "class": ["school"], "name": ["S"]}, [box(0, 0, 0.001, 0.001)])
    places = frame({"id": ["p", "q"], "category": ["elementary_school", "preschool"], "category_primary": ["elementary_school", "preschool"], "name": ["S", "K"],
                    "operating_status": ["open", "open"]}, [Point(0.0005, 0.0005), Point(0.005, 0.005)])
    monkeypatch.setattr(overture, "load", fake_load({"land_use": grounds, "place": places}))
    centres = load_overture(AOI)
    assert centres["name"].tolist() == ["S", "S", "K"]      # a place of another level than the grounds stays
    out = load_schools(AOI, sources=["overture"])
    assert out["source"].eq("overture").all() and str(out["level_primary"].dtype) == "boolean"


@pytest.mark.network
def test_overture_live():
    box_ = (-71.095, 42.362, -71.090, 42.366)
    assert len(overture.load("segment", box_))
    assert "category" in overture.load("place", box_)


def test_own_sources_go_first_or_where_they_are_named(tmp_path):
    built = {"a": lambda: "A", "b": lambda: "B"}
    mine = frame({"kind": ["x", "x"]}, [Point(0, 0), Point(50, 50)])
    own = {"mine": mine}
    assert list(overture.resolve(None, built, own)) == ["mine", "a", "b"]
    assert list(overture.resolve(["b"], built, own)) == ["mine", "b"]
    assert list(overture.resolve(["a", "mine", "b"], built, own)) == ["a", "mine", "b"]
    assert len(overture.resolve(None, built, own, aoi=(-1, -1, 1, 1))["mine"]) == 1   # only the area
    mine.to_file(tmp_path / "mine.gpkg")
    assert len(overture.resolve(None, built, {"mine": tmp_path / "mine.gpkg"})["mine"]) == 2
    for wrong, needs in (({"a": mine}, ()), (own, ("category",)), ({"mine": mine.set_crs(None, allow_override=True)}, ())):
        with pytest.raises(ValueError):
            overture.resolve(None, built, wrong, needs=needs)
