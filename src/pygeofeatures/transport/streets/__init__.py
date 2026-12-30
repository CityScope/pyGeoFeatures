"""Streets and paths.

Modules:
    combined: several sources by priority.
    worldwide: OpenStreetMap and Overture.
"""

from .combined import load_streets

__all__ = ["load_streets"]
