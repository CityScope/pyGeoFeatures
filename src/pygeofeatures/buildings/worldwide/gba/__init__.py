"""GlobalBuildingAtlas (GBA): building footprints with heights for the whole world, and building metrics.

    from pygeofeatures.buildings.worldwide import gba
    b = gba.fill_heights(gba.load_buildings(aoi, cache_dir))       # footprints, heights, built_m2
    cells = gba.h3_metrics(b, 11)                                  # buildingHeightMax/Median, buildingFootprintArea, builtFloorArea, ...
    built, prof = gba.built_area_raster(b, raster_path)            # built m2 on the grid of a raster

``loader.load`` returns the same buildings in the unified schema of :mod:`pygeofeatures.buildings`.
"""
from pygeofeatures.buildings.worldwide.gba.area import read_area
from pygeofeatures.buildings.worldwide.gba.cells import built_cells
from pygeofeatures.buildings.worldwide.gba.footprints import download_tiles, load_buildings, read_heights, tile_index, tile_name, tiles_for_bbox
from pygeofeatures.buildings.worldwide.gba.metrics import METRIC_COLUMNS, built_area_raster, fill_heights, h3_metrics, polygon_metrics, zone_metrics

__all__ = ["built_cells", "download_tiles", "load_buildings", "read_area", "read_heights", "tile_index", "tile_name", "tiles_for_bbox", "METRIC_COLUMNS",
           "built_area_raster", "fill_heights", "h3_metrics", "polygon_metrics", "zone_metrics"]
