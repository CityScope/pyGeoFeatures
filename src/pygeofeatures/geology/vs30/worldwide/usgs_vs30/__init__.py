"""USGS global Vs30 map, 30 arc seconds, m/s (public domain).

Topographic slope proxy (Wald and Allen, 2007) with regional maps embedded (Heath et al., 2020).
Water is published as 600 m/s.
"""

from .loader import URL, download

__all__ = ["URL", "download"]
