"""Copernicus DEM GLO-30 from the public AWS bucket, no key.

A surface model: heights in metres above the EGM2008 geoid, with buildings and trees.
"""

from .loader import NODATA, URL, download

__all__ = ["NODATA", "URL", "download"]
