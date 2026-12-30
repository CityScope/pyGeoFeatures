"""Geological units: the Macrostrat maps and readers of your own maps.

Modules:
    user: your own vector or raster geological map.
    worldwide.macrostrat: Macrostrat map units.
"""

from .user import read, read_raster
from .worldwide.macrostrat import load

__all__ = ["load", "read", "read_raster"]
