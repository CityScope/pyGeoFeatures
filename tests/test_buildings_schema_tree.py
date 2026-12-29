"""The schema tree of the building sources: ``buildings/<worldwide|regions/<country>>/.../<source>/schema.json`` below ``buildings/global_schema.json``."""
import json
from pathlib import Path

from pygeofeatures import buildings

ROOT = Path(buildings.__file__).resolve().parent
GLOBAL = {f["name"] for f in json.loads((ROOT / "global_schema.json").read_text(encoding="utf-8"))["fields"]}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def schemas():
    return [f for f in sorted(ROOT.rglob("schema.json")) if f.relative_to(ROOT).parts[0] in ("worldwide", "regions")]


def sources():
    return [f for f in schemas() if read(f).get("level") != "group"]


def groups_above(source):
    """Group schemas above a source, nearest first."""
    return [d / "schema.json" for d in source.parent.parents if ROOT in d.parents and (d / "schema.json").is_file()]


def to_global(source):
    names = read(source)["country_columns"]
    groups = groups_above(source)
    for g in groups[:-1]:
        up = read(g)["columns"]
        names = {c: up[n]["country_column"] for c, n in names.items() if "country_column" in up.get(n, {})}
    top = read(groups[-1])["columns"] if groups else {}
    return {c: top[n]["global"] for c, n in names.items() if top.get(n, {}).get("global")}


def test_cadaster_worldwide_fields_are_global():
    files = sorted((ROOT / "worldwide").glob("*/schema.json"))
    assert files
    for f in files:
        assert set(read(f)["fields"]) <= GLOBAL, f


def test_sources_sit_at_the_fixed_depth():
    assert sources()
    for f in sources():
        parts = f.relative_to(ROOT).parts
        assert len(parts) >= (3 if parts[0] == "worldwide" else 4), parts


def test_every_source_states_its_measurement():
    for f in sources():
        assert read(f).get("measurement") in ("count", "estimate", "model", "derived"), f


def test_country_columns_and_global_names_resolve():
    for f in sources():
        above = groups_above(f)
        if above:
            assert set(read(f)["country_columns"].values()) <= set(read(above[0])["columns"]), f
    for f in schemas():
        if read(f).get("level") == "group":
            assert {m["global"] for m in read(f)["columns"].values() if m.get("global")} <= GLOBAL, f


def test_worldwide_and_europe_products_keep_their_source_in_the_global_name():
    for f in sources():
        parts = f.relative_to(ROOT).parts
        if parts[0] == "worldwide" or "europe" in parts:
            for column, name in to_global(f).items():
                assert name.startswith(f"{read(f)['source']}_"), (f, column, name)


def test_no_schema_lists_what_is_below_it():
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)
    for f in schemas():
        assert "children" not in set(keys(read(f))), f
