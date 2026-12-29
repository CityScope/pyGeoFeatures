import json

import pandas as pd
import polars as pl
import pytest

from pygeofeatures.schema import load_schema, validate


def schema_file(tmp_path, columns):
    path = tmp_path / "schema.json"
    path.write_text(json.dumps({"columns": columns}))
    return path


def definition(type_, kind, **more):
    return {"scope": "global", "type": type_, "kind": kind, **more}


def test_problems(tmp_path):
    schema = load_schema(schema_file(tmp_path, {
        "students": definition("int", "count"), "level": definition("str", "categorical", categories=["a", "b"]),
        "share": definition("float", "share"), "height_m": definition("float", "numeric", range=[0, None]), "open": definition("bool", "text")}))
    table = pl.DataFrame({"students": [1.5, -2.0, None], "level": ["a", "c", None], "share": [0.5, 2.0, None], "height_m": [-1.0, 3.0, float("nan")], "open": ["y", None, None]})
    found = {(c, p): n for c, p, n in validate(table, schema).iter_rows()}
    assert found == {("students", "type"): 2, ("students", "negative"): 1, ("students", "not_integer"): 1, ("level", "category"): 1,
                     ("share", "share"): 1, ("height_m", "range"): 1, ("open", "type"): 1}


def test_valid_and_empty_tables():
    assert validate(pl.DataFrame({"osm_type": ["node"], "osm_id": [1], "other": [-1]})).is_empty()
    assert validate(pd.DataFrame({"osm_id": pd.Series([], dtype="int64")})).is_empty()


@pytest.mark.parametrize("bad", [{"scope": "city", "type": "int", "kind": "count"}, {"scope": "global", "type": "str", "kind": "categorical"},
                                 {"scope": "global", "type": "int", "kind": "count", "typo": 1}])
def test_bad_definition(tmp_path, bad):
    with pytest.raises(ValueError):
        load_schema(schema_file(tmp_path, {"x": bad}))
