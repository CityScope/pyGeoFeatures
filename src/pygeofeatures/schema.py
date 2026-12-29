"""Field definitions of the tables (``global_schema.json`` and the schema of each source) and their validation.

A schema file is ``{"columns": {name: definition}}``; the keys of a definition are the attributes of `Field`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Union

import polars as pl

GLOBAL_SCHEMA = Path(__file__).with_name("global_schema.json")
SCOPES = ("global", "country", "region")
TYPES = ("int", "float", "str", "bool")
KINDS = ("count", "numeric", "share", "ratio", "categorical", "text")
_REPORT = {"column": pl.Utf8, "problem": pl.Utf8, "rows": pl.Int64}


@dataclass(frozen=True)
class Field:
    """Definition of a column.

    Attributes:
        name: Column name.
        scope: ``global``, ``country`` or ``region``: the naming space of the name.
        type: ``int``, ``float``, ``str`` or ``bool``.
        kind: ``count``, ``numeric``, ``share``, ``ratio``, ``categorical`` or ``text``.
        universe: Column that a share or ratio refers to.
        categories: Valid values of a categorical column.
        range: ``(minimum, maximum)``, None on an open side.
        unit: Unit of the values.
        weight: Column that weights the values when areas are joined.
    """

    name: str
    scope: str
    type: str
    kind: str
    universe: Optional[str] = None
    categories: Optional[tuple] = None
    range: Optional[tuple] = None
    unit: Optional[str] = None
    weight: Optional[str] = None


def load_schema(*paths: Union[str, Path]) -> dict[str, Field]:
    """The fields of the global schema and of other schema files; later files replace earlier names.

    Args:
        paths: Schema files of sources.

    Returns:
        ``{column: Field}``.

    Raises:
        ValueError: A definition has an unknown key or value, or a categorical one no categories.
    """
    fields = {}
    for path in (GLOBAL_SCHEMA, *paths):
        for name, definition in json.loads(Path(path).read_text(encoding="utf-8"))["columns"].items():
            fields[name] = _field(name, definition)
    return fields


def _field(name: str, definition: Mapping) -> Field:
    unknown = set(definition) - (set(Field.__dataclass_fields__) - {"name"})
    if unknown:
        raise ValueError(f"column {name}: unknown keys {sorted(unknown)}")
    values = dict(definition)
    for key, valid in (("scope", SCOPES), ("type", TYPES), ("kind", KINDS)):
        if values.get(key) not in valid:
            raise ValueError(f"column {name}: {key} is {values.get(key)!r}, expected one of {valid}")
    for key in ("categories", "range"):
        if values.get(key) is not None:
            values[key] = tuple(values[key])
    if values["kind"] == "categorical" and not values.get("categories"):
        raise ValueError(f"column {name}: a categorical column needs categories")
    return Field(name=name, **values)


def validate(table: Any, schema: Optional[Mapping[str, Field]] = None) -> pl.DataFrame:
    """The problems of a table. Nulls are accepted; columns that are not in the schema are not looked at.

    Args:
        table: Polars, pandas or GeoPandas table.
        schema: See `load_schema`; None = the global schema.

    Returns:
        ``column``, ``problem`` (``type``, ``negative``, ``not_integer``, ``range``, ``category``, ``share``) and ``rows`` (values affected); empty when all is well.
    """
    schema = load_schema() if schema is None else schema
    found = []
    for name in (c for c in table.columns if c in schema):
        column = table[name] if isinstance(table, pl.DataFrame) else pl.from_pandas(table[name])
        found += [(name, problem, rows) for problem, rows in _problems(column, schema[name]) if rows]
    return pl.DataFrame(found, schema=_REPORT, orient="row")


def _problems(column: pl.Series, field: Field) -> list:
    column = column.drop_nulls()
    if column.is_empty():
        return []
    if column.dtype.is_float():
        column = column.drop_nans()
    dtype = column.dtype
    right = {
        "int": dtype.is_integer(),
        "float": dtype.is_float() or dtype.is_integer(),
        "str": dtype in (pl.Utf8, pl.Categorical, pl.Enum),
        "bool": dtype == pl.Boolean,
    }[field.type]
    out = [] if right else [("type", len(column))]
    if field.kind == "categorical":
        out.append(("category", int((~column.cast(pl.Utf8).is_in([str(c) for c in field.categories])).sum())))
    if not column.dtype.is_numeric():
        return out
    if field.kind == "count":
        out.append(("negative", int((column < 0).sum())))
        if column.dtype.is_float():
            out.append(("not_integer", int((column != column.floor()).sum())))
    if field.kind == "share":
        out.append(("share", int(((column < 0) | (column > 1)).sum())))
    if field.range is not None:
        low, high = field.range
        outside = (column < low if low is not None else column != column) | (column > high if high is not None else column != column)
        out.append(("range", int(outside.sum())))
    return out
