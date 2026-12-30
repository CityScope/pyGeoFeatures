import geopandas as gpd
import pytest
from shapely.geometry import LineString, Point, box

from pygeofeatures.priority import combine, select

CRS = 32619   # metres
X, Y = 330000.0, 4690000.0


def frame(*geoms, **columns):
    from shapely.affinity import translate

    return gpd.GeoDataFrame(columns, geometry=[translate(g, X, Y) for g in geoms], crs=CRS).to_crs(4326)


def test_polygon_is_added_only_away_from_the_better_ones():
    best = frame(box(0, 0, 10, 10))
    worse = frame(box(13, 0, 20, 10), box(17, 0, 25, 10), box(5, 5, 8, 8))   # 3 m away, 7 m away, inside
    out = combine({"best": best, "worse": worse}, buffer_m=5)
    assert list(out["source"]) == ["best", "worse"]
    assert out.to_crs(CRS).geometry.iloc[1].bounds[0] == pytest.approx(X + 17, abs=0.05)
    assert out.attrs["sources"]["worse"] == {"read": 3, "added": 1}


def test_clip_adds_the_uncovered_part():
    out = combine({"a": frame(box(0, 0, 10, 10)), "b": frame(box(5, 0, 15, 10), box(1, 1, 2, 2))}, 0, "clip")
    assert len(out) == 2
    assert out.to_crs(CRS).area.sum() == pytest.approx(150, rel=1e-3)


def test_line_that_joins_the_network_is_added_and_a_copy_is_not():
    main = frame(LineString([(0, 0), (500, 0)]))
    other = frame(LineString([(250, 0), (250, 300)]), LineString([(0, 8), (500, 8)]))
    out = combine({"a": main, "b": other}, 20, "length")
    assert out.attrs["sources"]["b"]["added"] == 1


def test_points_exclude_only_their_category():
    a = frame(Point(0, 0), kind=["school"])
    b = frame(Point(10, 0), Point(10, 0), Point(40, 0), kind=["school", "shop", "school"])
    assert list(combine({"a": a, "b": b}, 20, "distance", category="kind")["kind"]) == ["school", "shop", "school"]


def test_failed_source_is_reported():
    def down():
        raise OSError("server down")

    out = combine({"a": down, "b": lambda: frame(box(0, 0, 1, 1))}, 5)
    assert list(out["source"]) == ["b"] and "server down" in out.attrs["sources"]["a"]["error"]
    with pytest.raises(OSError):
        combine({"a": down}, 5, skip_errors=False)


def test_nothing_anywhere_and_bad_arguments():
    assert len(combine({"a": frame()}, 5)) == 0
    g = frame(box(0, 0, 1, 1)).to_crs(CRS).geometry
    with pytest.raises(ValueError):
        select(g, g, 5, "nearest")
    with pytest.raises(ValueError):
        select(g, g, -1)
