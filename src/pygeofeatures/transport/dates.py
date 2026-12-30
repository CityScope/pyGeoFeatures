"""Partial ISO 8601 dates (``2007``, ``2007-04``, ``2007-04-21``) and the test "did it exist on a day".

The length of the text is the precision. Bound of a start date: ``exact``, ``upper`` (existed at that date at the latest) or ``lower`` (not before it).
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any, Optional, Union

import numpy as np
import pandas as pd

PRECISIONS = {4: "year", 7: "month", 10: "day"}
_DATE = re.compile(r"\d{4}(-\d{2}(-\d{2})?)?")


def parse_date(text: Any) -> tuple[Optional[str], Optional[str]]:
    """A date as written in OpenStreetMap.

    Args:
        text: ``2007``, ``2007-04``, ``2007-04-21`` or ``before <date>``.

    Returns:
        ``(date, bound)``, bound ``exact`` or ``upper``; ``(None, None)`` for anything else (approximate, decade, impossible day).
    """
    if not isinstance(text, str):
        return None, None
    text, bound = text.strip(), "exact"
    if text.lower().startswith("before "):
        text, bound = text[7:].strip(), "upper"
    if not _DATE.fullmatch(text):
        return None, None
    try:
        dt.date.fromisoformat((text + "-01-01")[:10])
    except ValueError:
        return None, None
    return text, bound


def earliest(starts: list, rebuilt: list) -> Optional[int]:
    """The original opening among the dates of one thing.

    Args:
        starts: Partial ISO dates or None.
        rebuilt: Partial ISO dates of rebuilds or reopenings, or None; a start that is not clearly before them is one of them.

    Returns:
        Position of the earliest usable start; None if there is none.
    """
    works = [r for r in rebuilt if isinstance(r, str)]
    usable = [i for i, s in enumerate(starts) if isinstance(s, str) and all(s < r[: len(s)] for r in works)]
    return min(usable, key=lambda i: starts[i], default=None)


def existed(dates: pd.DataFrame, day: Union[str, dt.date]) -> pd.Series:
    """Whether each thing existed on a day.

    A year or month that holds the day is unknown. A closing day itself still counts as existing.

    Args:
        dates: Table with ``start_date``, ``end_date`` (partial ISO text) and ``bound``.
        day: The day, as a date or ``YYYY-MM-DD``.

    Returns:
        Boolean series with the index of ``dates``; missing = unknown.
    """
    day = np.datetime64(str(day)[:10], "D")
    start_first, start_last = _periods(dates["start_date"])
    end_first, end_last = _periods(dates["end_date"])
    bound = dates["bound"].to_numpy(dtype=object)
    by_day = (dates["start_date"].str.len() == 10).to_numpy(dtype=bool, na_value=False)
    # comparisons with NaT are False, so a missing date decides nothing
    started = np.where(by_day, start_first <= day, start_last < day) & (bound != "lower")
    not_yet = (start_first > day) & (bound != "upper")
    closed = end_last < day
    ending = (end_first <= day) & (end_last >= day) & (end_first != end_last)
    out = pd.array(np.zeros(len(dates), dtype=bool), dtype="boolean")
    out[:] = pd.NA
    out[started & ~ending] = True
    out[not_yet | closed] = False
    return pd.Series(out, index=dates.index, name="existed")


def _periods(column: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """First and last day of each partial date; NaT where empty."""
    first = np.full(len(column), np.datetime64("NaT"), dtype="datetime64[D]")
    last = first.copy()
    for length, unit in ((4, "Y"), (7, "M"), (10, "D")):
        rows = (column.str.len() == length).to_numpy(dtype=bool, na_value=False)
        if rows.any():
            period = column.to_numpy(dtype=object)[rows].astype(f"datetime64[{unit}]")
            first[rows] = period.astype("datetime64[D]")
            last[rows] = (period + 1).astype("datetime64[D]") - 1
    return first, last
