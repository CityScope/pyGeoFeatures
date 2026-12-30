"""Macrostrat geological map units, worldwide, no key (CC BY 4.0, https://macrostrat.org).

Read from its vector map tiles. Each unit cites its own map in the ``ref_*`` columns.
"""

from .loader import MAX_TILES, URL, load

__all__ = ["MAX_TILES", "URL", "load"]
