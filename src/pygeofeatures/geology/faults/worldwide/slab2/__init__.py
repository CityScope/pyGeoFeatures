"""Slab2 subduction interface geometry (USGS, public domain): depth, dip and strike grids.

Hayes, G. P. et al. (2018). Slab2, a comprehensive subduction zone geometry model. Science 362, 58-61.
"""

from .loader import BANDS, REGIONS, download, select_regions

__all__ = ["BANDS", "REGIONS", "download", "select_regions"]
