"""Land use: the OSM kinds, the cell shares and the global names."""
import geopandas as gpd
import h3
import pandas as pd
from pygeofeatures.landuse.worldwide.osm import loader
from shapely.geometry import Polygon


def test_kinds_from_tags():
    k = loader._kind
    assert k({"leisure": "park"}) == "park" and k({"natural": "water"}) == "water" and k({"boundary": "national_park"}) == "protected"
    assert k({"landuse": "forest"}) == "forest" and k({"natural": "wood"}) == "forest"
    assert k({"landuse": "farmland"}) == "farmland"
    assert k({"leisure": "park", "access": "private"}) is None     # a private garden is not public park


def test_industry_and_public_services_take_no_housing():
    k = loader._kind
    assert {k({"landuse": "industrial", "access": "private"}), k({"landuse": "railway"}), k({"aeroway": "aerodrome"}), k({"military": "barracks"})} == {"industrial"}
    assert {k({"amenity": "university"}), k({"amenity": "school", "access": "private"}), k({"landuse": "cemetery"}), k({"office": "government"})} == {"public"}
    assert k({"natural": "water", "leisure": "marina"}) == "water"
    assert all(k(t) is None for t in ({"landuse": "brownfield"}, {"amenity": "parking"}, {"office": "company"}))


def test_cell_shares_whole_and_half():
    c = h3.latlng_to_cell(41.0, 2.0, 9)
    ring = Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)])
    whole = gpd.GeoDataFrame({"kind": ["forest"]}, geometry=[ring.buffer(0.01)], crs=4326)
    out = loader.cell_shares(whole, [c]).iloc[0]
    assert abs(out["forest_share"] - 1) < 1e-6 and abs(out["unbuildable_share"] - 1) < 1e-6 and out["park_share"] == 0
    minx, miny, maxx, maxy = ring.bounds
    half = gpd.GeoDataFrame({"kind": ["water"]}, geometry=[ring.intersection(Polygon([(minx - 1, miny - 1), ((minx + maxx) / 2, miny - 1), ((minx + maxx) / 2, maxy + 1), (minx - 1, maxy + 1)]))], crs=4326)
    assert 0.3 < loader.cell_shares(half, [c]).iloc[0]["water_share"] < 0.7
    assert loader.cell_shares(whole.iloc[0:0], [c]).iloc[0]["unbuildable_share"] == 0


def test_shares_agree_with_the_exact_areas():
    c0 = h3.latlng_to_cell(41.0, 2.0, 9)
    cells = sorted(h3.grid_disk(c0, 6))
    from shapely.geometry import Point
    blob = Point(2.0, 41.0).buffer(0.012)
    got = loader.cell_shares(gpd.GeoDataFrame({"kind": ["park"]}, geometry=[blob], crs=4326), cells).set_index("h3_cell")["park_share"]
    for c in cells:
        ring = Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)])
        assert abs(got[c] - ring.intersection(blob).area / ring.area) < 0.03


def test_sea_is_right_of_the_coast():
    from shapely.geometry import LineString, Point
    north = gpd.GeoSeries([LineString([(2.0, 41.04), (2.3, 41.06)])], crs=4326)      # eastwards: land on the left (north), sea to the south
    s = loader.sea(north)
    assert s.contains(Point(2.15, 41.02)).any() and not s.contains(Point(2.15, 41.08)).any()
    island = gpd.GeoSeries([Point(2.05, 41.05).buffer(0.02).exterior], crs=4326)      # shapely draws it clockwise: sea inside, so a lagoon
    assert loader.sea(island).contains(Point(2.05, 41.05)).any()
    around = loader.sea(gpd.GeoSeries([island.iloc[0].reverse()], crs=4326))             # counter-clockwise: an island
    assert not around.contains(Point(2.05, 41.05)).any() and around.contains(Point(2.09, 41.09)).any()


def test_biosphere_reserves_are_not_protected_land():
    assert loader._kind({"boundary": "protected_area", "protection_title": "Reserva de la Biosfera"}) is None
    assert loader._kind({"boundary": "protected_area", "protection_title": "Parque Natural"}) == "protected"


def test_spain_inventory_columns():
    from pygeofeatures.landuse.regions.spain import miteco
    g = gpd.GeoDataFrame({"SITE_NAME": ["A", "B", "C"], "ODESIGNATE": ["Parque Nacional", "Parque Natural", "Reserva de la Biosfera"], "SITE_CODE_": ["1", "2", "3"], "Sup_ha": [5.0, 5.0, 5.0]},
                         geometry=[Polygon([(0, 40), (1, 40), (1, 41)])] * 3, crs=4326)
    out = miteco.tidy(g, "enp")
    assert out["name"].tolist() == ["A", "B"] and out["strict"].tolist() == [True, False] and set(out["kind"]) == {"protected"}


def test_a_coast_that_ends_inside_the_tile_still_has_two_sides():
    from shapely.geometry import LineString, Point
    s = loader.sea(gpd.GeoSeries([LineString([(2.03, 41.05), (2.07, 41.05)])], crs=4326))
    assert s.contains(Point(2.05, 41.02)).any() and not s.contains(Point(2.05, 41.08)).any()


def test_nature_reserves_are_protected_not_parks():
    assert loader._kind({"leisure": "nature_reserve"}) == "protected" and loader._kind({"leisure": "nature_reserve", "name": "Reserva da Biosfera Terras do Miño"}) is None


def test_classes_that_take_housing_change_no_unbuildable_share():
    k = loader._kind
    assert k({"landuse": "residential", "access": "private"}) == "residential" and k({"landuse": "retail"}) == "commercial" and k({"landuse": "vineyard"}) == "farmland"
    assert k({"landuse": "farmland", "boundary": "protected_area"}) == "protected"
    c = h3.latlng_to_cell(41.0, 2.0, 9)
    ring = Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)]).buffer(0.01)
    out = loader.cell_shares(gpd.GeoDataFrame({"kind": ["residential"]}, geometry=[ring], crs=4326), [c]).iloc[0]
    assert out["landuse"] == "residential" and out["unbuildable_share"] == 0 and out["residential_share"] > 0.99


def test_majority_ties_and_other():
    t = pd.DataFrame({"protected_share": [1.0, 0.0, None], "residential_share": [1.0, 0.0, None]})
    assert loader.majority(t).tolist() == ["residential", "other", None]


def test_area_shares_of_large_and_tiny_polygons():
    from shapely.geometry import box
    areas = gpd.GeoDataFrame({"kind": ["forest"]}, geometry=[box(1.9, 40.9, 2.0, 41.1)], crs=4326)
    polys = gpd.GeoSeries([box(1.98, 40.99, 2.02, 41.01), box(1.95, 41.0, 1.9501, 41.0001)], index=[7, 9], crs=4326)
    out = loader.area_shares(areas, polys)
    assert out.index.tolist() == [7, 9] and abs(out.loc[7, "forest_share"] - 0.5) < 0.1 and out.loc[9, "landuse"] == "forest"
