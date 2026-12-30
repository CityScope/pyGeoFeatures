"""Natural hazards.

Modules:
    worldwide: USGS earthquake catalogue.
"""

from .worldwide.usgs import earthquakes

__all__ = ["earthquakes"]
