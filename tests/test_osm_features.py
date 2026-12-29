import json

import geopandas as gpd
import pytest
import shapely

from pygeofeatures.osm import admin_boundary, extracts, load_features, load_relations, load_ways, tag_columns

NODES = {1: (0, 0), 2: (10, 0), 3: (10, 10), 4: (0, 10), 5: (4, 4), 6: (6, 4), 7: (6, 6), 8: (4, 6), 9: (50, 50)}
WAYS = [(1, (1, 2, 3), {}), (2, (3, 4, 1), {}), (3, (5, 6, 7, 8, 5), {"leisure": "park", "name": "Inner"}), (4, (1, 2), {"highway": "path"}), (5, (5, 6, 7, 5), {"highway": "service"})]
RELATIONS = [(1, [("way", 1, "outer"), ("way", 2, "outer"), ("way", 3, "inner")], {"boundary": "administrative", "admin_level": "8", "name": "Town"}),
             (2, [("node", 5, "stop"), ("way", 4, ""), ("node", 9, "stop")], {"route": "bus", "ref": "1"})]


@pytest.fixture()
def pbf(tmp_path):
    osmium = pytest.importorskip("osmium")
    pytest.importorskip("duckdb")
    tag = lambda t: "".join(f'<tag k="{k}" v="{v}"/>' for k, v in t.items())
    text = "".join(f'<node id="{i}" lon="{x}" lat="{y}" version="1">{tag({"amenity": "school", "id": "a"} if i in (5, 9) else {})}</node>' for i, (x, y) in NODES.items())
    text += "".join(f'<way id="{i}" version="1">{"".join("<nd ref=%s/>" % chr(34).join(["", str(n), ""]) for n in r)}{tag(t)}</way>' for i, r, t in WAYS)
    text += "".join(f'<relation id="{i}" version="1">{"".join("<member type=%r ref=%r role=%r/>" % (k, str(n), role) for k, n, role in m)}{tag(t)}</relation>' for i, m, t in RELATIONS)
    src = tmp_path / "t.osm"
    src.write_text(f'<?xml version="1.0"?><osm version="0.6">{text}</osm>')
    out = tmp_path / "t.osm.pbf"
    with osmium.SimpleWriter(str(out)) as w:
        for o in osmium.FileProcessor(str(src)):
            w.add(o)
    return out


def test_points_areas_and_lines(pbf):
    f = load_features([{"amenity": "school"}, {"leisure": "*"}, {"highway": ["path", "service"]}], (-1, -1, 11, 11), pbf)
    kinds = {(t, i): shapely.from_wkb(g).geom_type for t, i, g in f.select("osm_type", "osm_id", "geometry").iter_rows()}
    assert kinds == {("node", 5): "Point", ("way", 3): "Polygon", ("way", 4): "LineString", ("way", 5): "LineString"}   # node 9 is outside; a closed road is no area
    assert load_features({"leisure": "park", "name": "Other"}, None, pbf).is_empty()
    columns = tag_columns(f)
    assert columns.filter(columns["osm_id"] == 3)["name"].item() == "Inner" and "tag_id" not in columns.columns


def test_relation_areas_have_their_holes(pbf):
    f = load_features({"boundary": "administrative"}, None, pbf)
    assert shapely.from_wkb(f["geometry"][0]).area == pytest.approx(96)
    assert admin_boundary(1, 1, "town", pbf=pbf)["name"].item() == "Town"
    assert admin_boundary(5, 5, pbf=pbf) is None and admin_boundary(1, 1, "city", pbf=pbf) is None      # in the hole; another name


def test_area_shape_and_kept_result(pbf):
    corner = gpd.GeoDataFrame(geometry=[shapely.Polygon([(-1, -1), (11, -1), (-1, 11)])], crs=4326).to_crs(3857)
    assert load_features({"amenity": "school"}, corner, pbf).height == 1
    assert len(list((pbf.parent / "features").glob("*.parquet"))) == 1
    assert load_features({"amenity": "school"}, corner, pbf, clip=False).height == 1
    assert load_features({"amenity": "school"}, None, pbf, keep=False).height == 2


def test_members_of_relations(pbf):
    r = load_relations({"route": "bus"}, None, pbf)[0]
    assert [m["type"] for m in r["members"]] == ["node", "way", "node"] and r["members"][1]["geometry"] == [(0, 0), (0, 10)] and r["members"][2]["lat"] == 50
    assert load_relations({"route": "bus"}, (100, 0, 101, 1), pbf) == [] and load_relations(None, None, pbf, ids=[1])[0]["tags"]["name"] == "Town"


def test_way_points_in_order(pbf):
    ways, points = load_ways(pbf, {"highway": "path"})
    assert ways["way_id"].to_list() == [4] and points["node_id"].to_list() == [1, 2]


class _Answer:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def test_one_index_request_and_reuse_of_a_larger_extract(tmp_path, monkeypatch):
    region = lambda name, size: {"properties": {"name": name, "urls": {"pbf": f"https://example.org/{name}-latest.osm.pbf"}}, "geometry": json.loads(shapely.to_geojson(shapely.box(0, 0, size, size)))}
    asked = []

    def get(url, **kw):
        asked.append(url)
        if not url.endswith("index-v1.json"):
            raise AssertionError("nothing to download")
        return _Answer({"features": [region("small", 1), region("near", 1.5), region("huge", 10)]})

    monkeypatch.setattr(extracts.requests, "get", get)
    aoi = gpd.GeoDataFrame(geometry=[shapely.box(0.1, 0.1, 0.2, 0.2)], crs=4326)
    (tmp_path / "huge.osm.pbf").touch()
    (tmp_path / "near.osm.pbf").touch()
    assert extracts.download_geofabrik(aoi, str(tmp_path)).endswith("near.osm.pbf")
    assert extracts.download_geofabrik(aoi, str(tmp_path)).endswith("near.osm.pbf") and len(asked) == 1
    (tmp_path / "near.osm.pbf").unlink()
    with pytest.raises(AssertionError):       # the huge one is not used in place of the small one
        extracts.download_geofabrik(aoi, str(tmp_path))
