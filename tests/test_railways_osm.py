import polars as pl
import pytest
import shapely
import geopandas as gpd

from pygeofeatures.transport.railways.worldwide import osm as osm_rail
from pygeofeatures.transport.railways.worldwide.osm.loader import SCHEMA

OSM = """<?xml version="1.0"?><osm version="0.6">
<node id="1" lat="0" lon="0" version="1"/><node id="2" lat="0" lon="0.01" version="1"/><node id="3" lat="0" lon="0.02" version="1"/><node id="4" lat="5" lon="5" version="1"/><node id="5" lat="5" lon="5.01" version="1"/>
{}</osm>"""
WAY = '<way id="{}" version="1">{}{}</way>'


@pytest.fixture()
def pbf(tmp_path):
    osmium = pytest.importorskip("osmium")
    ways = [(1, (1, 2), {"railway": "subway", "tunnel": "yes"}), (2, (2, 3), {"railway": "subway", "bridge": "viaduct"}), (3, (3, 2, 1), {"railway": "tram", "tunnel": "no"}),
            (4, (1, 3), {"railway": "rail", "service": "yard"}), (5, (1, 3), {"railway": "construction"}), (6, (4, 5), {"railway": "rail", "tunnel": "building_passage"}), (7, (1, 3), {"highway": "path"})]
    src = tmp_path / "t.osm"
    src.write_text(OSM.format("".join(WAY.format(i, "".join(f'<nd ref="{n}"/>' for n in r), "".join(f'<tag k="{k}" v="{v}"/>' for k, v in t.items())) for i, r, t in ways)))
    out = tmp_path / "t.osm.pbf"
    with osmium.SimpleWriter(str(out)) as w:
        for o in osmium.FileProcessor(str(src)):
            w.add(o)
    return str(out)


def test_alignment_length_and_filters(pbf):
    t = osm_rail.load_railways(pbf)
    assert dict(t.select("way_id", "alignment").iter_rows()) == {1: "underground", 2: "bridge", 3: "overground", 6: "overground"}
    length = dict(t.select("way_id", "length_m").iter_rows())
    assert length[1] == pytest.approx(1111.95, abs=0.5) and length[3] == pytest.approx(2 * length[1], rel=1e-6)
    line = shapely.from_wkb(t.filter(pl.col("way_id") == 3)["geometry"][0])
    assert list(line.coords)[0] == (0.02, 0.0) and len(line.coords) == 3   # the order of the nodes of the way


def test_aoi_service_tracks_and_repeated_extracts(pbf):
    aoi = gpd.GeoDataFrame(geometry=[shapely.box(-0.1, -0.1, 0.1, 0.1)], crs=4326)
    assert set(osm_rail.load_railways(pbf, aoi)["way_id"]) == {1, 2, 3}
    assert set(osm_rail.load_railways([pbf, pbf], aoi, service_tracks=True)["way_id"].to_list()) == {1, 2, 3, 4}
    assert osm_rail.load_railways([pbf, pbf]).height == 4
    assert osm_rail.load_railways(pbf, kinds=("monorail",)).is_empty()


def test_file_without_tracks(pbf):
    assert list(osm_rail.load_railways(pbf, kinds=("monorail",)).columns) == list(SCHEMA)
