# Schemas

A schema file is `{"columns": {name: definition}}`.

| Key | Values |
|---|---|
| `scope` | `global`, `country`, `region` |
| `type` | `int`, `float`, `str`, `bool` |
| `kind` | `count`, `numeric`, `share`, `ratio`, `categorical`, `text` |
| `universe` | column a share or ratio refers to |
| `categories` | valid values, needed for `categorical` |
| `range` | `[minimum, maximum]`, `null` = open |
| `unit` | unit of the values |
| `weight` | column that weights the values when areas are joined |

Dates (`start_date`, `end_date`) are partial ISO 8601 text; `bound` qualifies the start date ([Opening dates](opening_dates.md)).

```python
import polars as pl
from pygeofeatures.schema import load_schema, validate

table = pl.DataFrame({"osm_type": ["node", "area"], "osm_id": [1, 2]})
print(validate(table, load_schema()))          # one row: osm_type, category, 1
```

`validate` reports `type`, `negative` and `not_integer` (counts), `range`, `category` and `share` (outside 0 to 1). Nulls are accepted.
