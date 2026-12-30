"""Every Overture Maps type for one area, and the order of the sources of the combined functions.

Modules:
    catalog: the types, their default columns and the flattening of nested fields.
    loader: read one type for an area, cached per area and release.
    order: sources of a combined function, best first.
"""

from .catalog import COLUMNS, KINDS, osm_element
from .loader import load
from .order import in_spain, merged, resolve

__all__ = ["COLUMNS", "KINDS", "in_spain", "load", "merged", "osm_element", "resolve"]
