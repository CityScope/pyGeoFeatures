"""GHS-BUILT-H R2023A: average height of the buildings of each cell of about 100 m, 2018 (European Commission, JRC).

It is a statistic of a cell, not the height of a building. All the buildings of a cell get the same value. Use it to compare
districts or where nothing else exists. The value is the average net building height (ANBH), over the built part of the cell.

    from pygeofeatures.buildings.worldwide import ghsl_height
    raster = ghsl_height.download(aoi)
    metres = ghsl_height.heights(footprints)

Pesaresi, M. and Politis, P. (2023). GHS-BUILT-H R2023A. European Commission, Joint Research Centre.
"""

from .loader import EPOCH, download, heights

__all__ = ["EPOCH", "download", "heights"]
