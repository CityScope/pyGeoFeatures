"""GEM Global Active Faults database, harmonized version (CC BY-SA 4.0).

Styron, R. and Pagani, M. (2020). The GEM Global Active Faults Database. Earthquake Spectra 36(1_suppl), 160-180.
"""

from .loader import MAPPING, URL, load

__all__ = ["MAPPING", "URL", "load"]
