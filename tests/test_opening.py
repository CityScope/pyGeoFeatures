import geopandas as gpd
import pandas as pd
import pytest
import shapely

from pygeofeatures.clients import SparqlClient, wikidata
from pygeofeatures.transport import existed, opening_dates, parse_date
from pygeofeatures.transport.osm_tags import osm_dates
from pygeofeatures.transport.stations import load_osm_stations, load_wikidata_stations
from pygeofeatures.transport.stations.table import station_table
from pygeofeatures.transport.stations.worldwide import osm as osm_stations

BOX = (-3.8, 40.3, -3.6, 40.5)


def row(qid, prop=None, time=None, precision="11", lon=-3.7, lat=40.4):
    out = {"item": f"http://www.wikidata.org/entity/{qid}", "itemLabel": qid + " name", "coord": f"Point({lon} {lat})"}
    return out if prop is None else {**out, "prop": prop, "time": f"{time}T00:00:00Z", "precision": precision}


class Fake:
    def __init__(self, rows):
        self.rows, self.asked = rows, []

    def query(self, sparql):
        self.asked.append(sparql)
        return self.rows


def station(mode, start, lat=40.4, end=None, name=None, disused=False, source="s"):
    return {"name": name, "mode": mode, "start_date": start, "end_date": end, "bound": "exact" if start else None, "source": source,
            "source_id": "x", "disused": disused, "geometry": shapely.Point(-3.7, lat)}


def points(modes, lats, **columns):
    return gpd.GeoDataFrame({"mode": modes, **columns}, geometry=[shapely.Point(-3.7, y) for y in lats], crs=4326)


def test_wikidata_dates():
    rows = [row("Q1", "P571", "2001-05-05"), row("Q1", "P1619", "2007-04-21"), row("Q1", "P1619", "2010-01-01"),
            row("Q2", "P571", "1990-01-01", "9"), row("Q2", "P576", "2000-03-00", "10"),
            row("Q3", "P1619", "1950-01-01", "8"), row("Q4"),
            row("Q5", "P1619", "1920-01-01"), row("Q5", "P1619", "1990-01-01"), row("Q5", "P3999", "1950-01-01")]
    table = load_wikidata_stations(BOX, ["metro"], Fake(rows)).set_index("source_id")
    assert table.loc["Q1", ["start_date", "source", "start_precision"]].tolist() == ["2007-04-21", "wikidata:P1619", "day"]
    assert table.loc["Q2", ["start_date", "end_date", "source"]].tolist() == ["1990", "2000-03", "wikidata:P571"]
    assert pd.isna(table.loc["Q3", "start_date"]) and pd.isna(table.loc["Q4", "bound"])
    assert table.loc["Q5", "start_date"] == "1920-01-01" and pd.isna(table.loc["Q5", "end_date"])
    assert load_wikidata_stations(BOX, ["bus"], Fake([])).empty


def test_parse_and_osm_dates():
    assert parse_date("2007-04") == ("2007-04", "exact") and parse_date("before 1990") == ("1990", "upper")
    for text in ("~1990", "1990s", "2007-02-30", None):
        assert parse_date(text) == (None, None)
    assert osm_dates({"opening_date": "2007"})["source"] == "osm:opening_date"


def test_existed():
    table = pd.DataFrame({
        "start_date": ["2007-04-21", "2007-04-21", "2007", "2007", "2010", "2010", "1990", None, None, "2000"],
        "end_date": [None, "2008-01-01", None, None, None, None, "2000", "2000", None, "2007"],
        "bound": ["exact", "exact", "exact", "upper", "upper", "exact", "lower", None, None, "exact"]}, dtype=object)
    got = existed(table, "2007-04-21")
    assert [None if pd.isna(v) else bool(v) for v in got] == [True, True, None, None, None, False, False, False, None, None]
    assert bool(existed(table, "2007-04-20").iloc[0]) is False
    assert pd.isna(existed(table, "1995-01-01").iloc[6])   # not older than the road: nothing about later days


def test_matching():
    first = station_table([station("metro", "2000", 40.4), station("metro", None, 40.41), station("rail", "1900", 40.4),
                           station("tram", "2001", 40.42, name="B"), station("tram", "2002", 40.42001, name="A"),
                           station("metro", "1970", 40.43, disused=True)], None)
    second = station_table([station("metro", "2005", 40.41, source="second"), station("metro", "1999", 40.4, source="second")], None)
    got = opening_dates(points(["metro", "metro", "rail", "tram", "metro", "ferry", None], [40.4001, 40.41, 40.4, 40.42, 40.43, 40.4, 40.4],
                               name=["", "", "", "A", "", "", ""]), BOX, stations=[first, second])
    assert got["start_date"].fillna("").tolist() == ["2000", "2005", "1900", "2002", "", "", "2000"]
    assert got["source"].tolist()[1] == "second" and got["distance_m"].iloc[0] == pytest.approx(11.1, abs=0.3)


def test_bus_takes_the_nearest_road():
    roads = gpd.GeoDataFrame({"start_date": ["1980", None, "1950"], "end_date": None, "bound": ["exact", None, "exact"], "source": "osm",
                              "source_id": ["way/1", "way/2", "way/3"], "disused": False},
                             geometry=[shapely.LineString([(-3.71, y), (-3.69, y)]) for y in (40.4, 40.41, 40.4102)], crs=4326)
    stops = points(["bus", "bus", "bus", "metro"], [40.4001, 40.41, 40.45, 40.4])
    got = opening_dates(stops, BOX, stations=[station_table([], None)], roads=roads)
    assert got.loc[0, ["start_date", "bound", "source"]].tolist() == ["1980", "lower", "osm:road"]
    assert got["start_date"].iloc[1:].isna().all()     # the nearest road has no date
    assert got["end_date"].isna().all()


def test_empty_points_and_bad_input():
    assert opening_dates(points([], []), BOX).empty
    with pytest.raises(ValueError):
        opening_dates(points(["bus"], [40.4]), BOX, mode="kind")


def test_osm_stations(monkeypatch):
    tags = [{"railway": "station", "station": "subway", "start_date": "2007"}, {"disused:railway": "station", "end_date": "1990"}, {"highway": "bus_stop"}]
    found = pl_frame(tags)
    monkeypatch.setattr(osm_stations, "load_features", lambda *a, **k: found)
    table = load_osm_stations(BOX)
    assert table["mode"].tolist() == ["metro", "rail", "bus"] and table["disused"].tolist() == [False, True, False]


def pl_frame(tags):
    import json

    import polars as pl

    return pl.DataFrame({"osm_type": "node", "osm_id": list(range(len(tags))), "tags": [json.dumps(t) for t in tags],
                         "geometry": [shapely.to_wkb(shapely.Point(-3.7, 40.4))] * len(tags)})


def test_client_retries_and_keeps(tmp_path, monkeypatch):
    class Answer:
        def __init__(self, status):
            self.status_code, self.headers = status, {}

        def raise_for_status(self):
            assert self.status_code == 200

        def json(self):
            return {"results": {"bindings": [{"item": {"value": "a"}}]}}

    answers, sent = [Answer(429), Answer(200)], []
    monkeypatch.setattr(wikidata.requests, "post", lambda *a, **k: sent.append(k) or answers.pop(0))
    monkeypatch.setattr(wikidata.time, "sleep", lambda s: None)
    client = SparqlClient(tmp_path)
    assert client.query("q") == [{"item": "a"}] == client.query("q") and len(sent) == 2
    assert "@" not in sent[0]["headers"]["User-Agent"]


@pytest.mark.network
def test_madrid_legazpi(tmp_path):
    table = load_wikidata_stations((-3.70, 40.385, -3.69, 40.397), ["metro"], cache_dir=tmp_path)
    assert len(table) and table["start_date"].notna().any()
