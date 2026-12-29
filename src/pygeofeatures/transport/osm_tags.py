"""Dates in OpenStreetMap tags (https://wiki.openstreetmap.org/wiki/Key:start_date)."""
from __future__ import annotations

from .dates import parse_date

#: lifecycle prefixes of things no longer in use
PREFIXES = ("disused:", "abandoned:")


def osm_dates(tags: dict) -> dict:
    """Dates of an element.

    Args:
        tags: Its tags.

    Returns:
        ``start_date``, ``end_date``, ``bound`` and ``source``; empty values are None.
    """
    for key in ("start_date", "opening_date"):
        start, bound = parse_date(tags.get(key))
        if start:
            break
    end, end_bound = parse_date(tags.get("end_date"))
    if end_bound != "exact":
        end = None
    source = f"osm:{key}" if start else "osm:end_date" if end else "osm"
    return {"start_date": start, "end_date": end, "bound": bound, "source": source}
