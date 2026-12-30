"""FABDEM V1-2 (University of Bristol and Fathom), no key.

A bare earth model: Copernicus GLO-30 with buildings and forests removed, metres above the EGM2008 geoid.

Licence CC BY-NC-SA 4.0, non commercial use only. It is never a default, it is used only when named.
"""

from .loader import NODATA, URL, download

__all__ = ["NODATA", "URL", "download"]
