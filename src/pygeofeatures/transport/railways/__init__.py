"""Railway, metro and tram tracks.

Modules:
    combined: several sources by priority.
    worldwide: OpenStreetMap and Overture.
"""

from .combined import load_tracks

__all__ = ["load_tracks"]
