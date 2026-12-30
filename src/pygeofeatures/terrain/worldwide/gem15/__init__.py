"""GEM-15 v1.1 (Google Research): ground and surface elevation at 15 m from stereo satellite images, read without a key.

    from pygeofeatures.terrain import gem15
    ground = gem15.download(aoi)              # bare earth
    surface = gem15.download(aoi, band="dsm") # with buildings and trees
"""
from .loader import BANDS, NODATA, URL, download

__all__ = ["BANDS", "NODATA", "URL", "download"]
