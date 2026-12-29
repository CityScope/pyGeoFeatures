import json

import pytest
import shapely

from pygeofeatures import cache
from pygeofeatures.osm import choose_source, extracts, load_features, overpass

SMALL = (0.0, 0.0, 0.01, 0.01)       # about 1.2 km2
LARGE = (0.0, 0.0, 0.1, 0.1)
INDEX = {"features": [{"properties": {"name": name, "urls": {"pbf": f"https://x/{name}-latest.osm.pbf"}}, "geometry": shapely.geometry.mapping(shapely.box(-d, -d, d, d))}
                      for name, d in (("near", 1), ("far", 20))]}
ELEMENTS = [{"type": "node", "id": 1, "lat": 0.005, "lon": 0.005, "tags": {"amenity": "school"}},
            {"type": "way", "id": 2, "tags": {"amenity": "school"}, "geometry": [{"lat": a, "lon": b} for a, b in ((0, 0), (0, 0.002), (0.002, 0.002), (0, 0))]},
            {"type": "relation", "id": 3, "tags": {"amenity": "school"}, "members": [
                {"type": "way", "ref": 4, "role": "outer", "geometry": [{"lat": a, "lon": b} for a, b in ((0, 0), (0, 1), (1, 1), (1, 0), (0, 0))]}]}]


class Answer:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"elements": ELEMENTS}


@pytest.fixture()
def calls(tmp_path, monkeypatch):
    asked = []
    (tmp_path / "geofabrik_index.json").write_text(json.dumps(INDEX))
    monkeypatch.setattr(overpass.requests, "post", lambda url, **kwargs: asked.append(kwargs) or Answer())
    monkeypatch.setattr(extracts.requests, "get", lambda *a, **k: pytest.fail("network"))
    return asked


def test_local_extract_first(tmp_path, calls):
    (tmp_path / "far.osm.pbf").write_bytes(b"x")
    assert choose_source(SMALL, str(tmp_path)).path.endswith("far.osm.pbf")
    (tmp_path / "near-latest.osm.pbf").write_bytes(b"x")
    assert choose_source(SMALL, str(tmp_path)).path.endswith("near-latest.osm.pbf")


def test_extract_that_does_not_cover_is_not_used(tmp_path, calls):
    (tmp_path / "near.osm.pbf").write_bytes(b"x")
    assert choose_source((5.0, 5.0, 5.01, 5.01), str(tmp_path)).kind == "overpass"


def test_size_decides_without_extract(tmp_path, calls):
    assert choose_source(SMALL, str(tmp_path)).kind == "overpass"
    assert choose_source(LARGE, str(tmp_path)).kind == "download"
    assert choose_source(SMALL, str(tmp_path), overpass_max_km2=0).kind == "download"


def test_overpass_features_are_cached(tmp_path, calls):
    found = load_features({"amenity": "school"}, SMALL, output_folder=str(tmp_path))
    assert found["osm_type"].to_list() == ["node", "way", "relation"]
    assert [shapely.from_wkb(g).geom_type for g in found["geometry"]] == ["Point", "Polygon", "Polygon"]
    assert load_features({"amenity": "school"}, SMALL, output_folder=str(tmp_path)).equals(found)
    assert len(calls) == 1 and calls[0]["headers"]["User-Agent"] == "pygeofeatures"


def test_query(tmp_path):
    query = overpass.build_query([{"highway": ["path", "a.b"], "name": "*"}], SMALL, ("way",))
    assert '["highway"~"^(path|a\\\\.b)$"]["name"](0.0,0.0,0.01,0.01)' in query and "(pivot.a)" in query


def test_calls_are_apart(monkeypatch):
    slept = []
    monkeypatch.setattr(overpass.time, "sleep", slept.append)
    throttle = overpass._Throttle()
    throttle.wait()
    throttle.wait()
    assert slept[-1] > 0.4


def test_cache_folder(tmp_path, monkeypatch):
    monkeypatch.setenv(cache.ENV_VAR, str(tmp_path))
    assert cache.osm_folder() == str(tmp_path / "osm")
