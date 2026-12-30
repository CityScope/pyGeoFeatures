from pathlib import Path

import polars as pl

from pygeofeatures.education import load_osm, load_spain
from pygeofeatures.education.regions.spain.rcd import loader as rcd
from pygeofeatures.education.worldwide.osm import loader as osm
from pygeofeatures.schema import load_schema, validate

SCHEMA = Path(rcd.__file__).with_name("schema.json")


def test_osm_levels_and_ownership(monkeypatch):
    tags = [{"amenity": "school", "isced:level": "1;2", "operator:type": "religious", "students": "300"}, {"amenity": "university"}, {"amenity": "school"}]
    names = sorted({k for t in tags for k in t})
    features = pl.DataFrame({"osm_type": ["node"] * 3, "osm_id": [1, 2, 3], "geometry": [bytes.fromhex("0101000000" + "0" * 32)] * 3,
                             **{n: [t.get(n) for t in tags] for n in names}})
    monkeypatch.setattr(osm, "load_features", lambda *a, **k: features)
    monkeypatch.setattr(osm, "tag_columns", lambda f: f)
    found = load_osm((-1, -1, 1, 1))
    assert found["level_primary"].fillna(False).tolist() == [True, False, False]
    assert found["level_university"].isna().tolist() == [False, False, True]
    assert found["ownership"].tolist()[0] == "private" and found["students"].tolist()[0] == 300
    assert validate(found.drop(columns="geometry")).is_empty()


def test_spain_joins_register_and_locations(tmp_path, monkeypatch):
    gisco = tmp_path / "gisco_es.csv"
    gisco.write_text("\ufeffid,name,lat,lon,public_private,facility_type\nES_04000001,A,0.5,0.5,PUBLIC,IES\nES_04000002,B,0.5,0.6,PRIVATE,\nES_28000001,C,9,9,PUBLIC,\n")
    monkeypatch.setattr(rcd, "cached", lambda *a, **k: gisco)
    asked = []

    def listed(province, filters, cache):
        asked.append(province)
        return ["04000001"] if filters.get("nivel") == "141" else []

    monkeypatch.setattr(rcd, "_listed", listed)
    found = load_spain((0, 0, 1, 1), cache_dir=tmp_path)
    assert found["source_id"].tolist() == ["04000001", "04000002"] and set(asked) == {"04"}
    assert found["es_formacion_profesional"].tolist() == [True, False] and found["ownership"].tolist() == ["public", "private"]
    assert validate(found.drop(columns="geometry"), load_schema(SCHEMA)).is_empty()
    assert load_spain((0, 0, 1, 1), detail=False, cache_dir=tmp_path)["level_primary"].isna().all()
