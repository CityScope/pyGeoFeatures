"""Columns shared by the education sources."""
from __future__ import annotations

import pandas as pd

LEVELS = ("early", "primary", "secondary", "university", "other_tertiary")
COLUMNS = ("name", "ownership", *(f"level_{level}" for level in LEVELS), "students", "source", "source_id")


def typed(table: pd.DataFrame) -> pd.DataFrame:
    """The table with the types of the schema; absent values stay null."""
    return table.astype({**{f"level_{level}": "boolean" for level in LEVELS}, "students": "Int64"})
