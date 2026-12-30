"""Vs30, the time-averaged shear wave velocity of the top 30 m, as published.

Modules:
    worldwide.usgs_vs30: USGS global map.
"""

from .worldwide.usgs_vs30 import download

__all__ = ["download"]
