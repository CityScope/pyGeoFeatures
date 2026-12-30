"""Station names without what differs between sources."""
from __future__ import annotations

import re
from typing import Any

from geohierarchy.naming import normalize_text

_GENERIC = {"station", "stop", "estacion", "estacio", "apeadero", "parada", "metro", "subway", "railway", "train", "halt", "bahnhof", "gare", "de", "del", "la", "el", "the"}


def clean_name(name: Any) -> str:
    """A name without accents, punctuation, apostrophes and generic words.

    Args:
        name: The name; anything else than text counts as none.

    Returns:
        Lower case words; empty without a name.
    """
    if not isinstance(name, str):
        return ""
    words = re.sub(r"[\W_]+", " ", re.sub(r"['’]", "", normalize_text(name))).split()
    return " ".join([w for w in words if w not in _GENERIC] or words)


def similar_names(a: Any, b: Any) -> bool:
    """Whether the words of one name are all in the other (`clean_name`); False without a name."""
    x, y = set(clean_name(a).split()), set(clean_name(b).split())
    return bool(x and y) and (x <= y or y <= x)
