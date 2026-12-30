"""Overture ``segment`` rows as OpenStreetMap-like roads and tracks."""
from __future__ import annotations

from typing import Any, List, Optional, Sequence, Tuple

import shapely
from shapely.ops import substring


def highway_of(cls: Optional[str], subclass: Optional[str], flags: Any) -> Optional[str]:
    """The ``highway`` value of a road segment.

    Args:
        cls: Its ``class``.
        subclass: Its ``subclass``.
        flags: Its ``road_flags``.

    Returns:
        The value, ``road`` for an unknown class; None without a class.
    """
    if cls is None:
        return None
    if cls == "unknown":
        return "road"
    link = subclass == "link" or "is_link" in flag_values(flags)
    return f"{cls}_link" if link and cls in ("motorway", "trunk", "primary", "secondary", "tertiary") else cls


def flag_values(flags: Any) -> set:
    """Every flag of a segment, whatever part of it they cover.

    Args:
        flags: ``road_flags`` or ``rail_flags``.

    Returns:
        The flags.
    """
    return set() if flags is None or isinstance(flags, float) else {v for f in flags for v in f["values"]}


def stretches(line: shapely.LineString, flags: Any, wanted: Sequence[str]) -> List[Tuple[shapely.LineString, set]]:
    """A line cut where the wanted flags start and end.

    Args:
        line: Geometry of a segment.
        flags: Its ``road_flags`` or ``rail_flags``; ``between`` gives the shares of the length (None = all of it).
        wanted: Flags that cut.

    Returns:
        ``(piece, flags of the piece)`` in the order of the line.
    """
    ranges = []
    for f in [] if flags is None or isinstance(flags, float) else flags:
        values = set(f["values"]) & set(wanted)
        if values:
            a, b = (0.0, 1.0) if f["between"] is None else (float(x) for x in f["between"])
            ranges.append((a, b, values))
    cuts = sorted({0.0, 1.0, *(x for a, b, _ in ranges for x in (a, b))})
    out = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        on = set().union(*(v for x0, x1, v in ranges if x0 <= a and b <= x1))
        piece = line if (a, b) == (0.0, 1.0) else substring(line, a, b, normalized=True)
        if piece.geom_type == "LineString":
            out.append((piece, on))
    return out
