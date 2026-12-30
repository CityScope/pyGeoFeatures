"""Active faults: one schema for every source and their combination by priority.

Modules:
    table: the common columns and the reader of your own files.
    combine: several sources in an order of priority.
    worldwide.gem: GEM Global Active Faults.
    worldwide.slab2: subduction slab geometry (rasters).
"""

from .combine import BUFFER_M, SOURCES, load_faults
from .table import read_faults, standardize

__all__ = ["BUFFER_M", "SOURCES", "load_faults", "read_faults", "standardize"]
