"""Land use: parks, water, the sea, protected areas, forest, industry and transport, public services (no housing), and residential, commercial and farmland.

    from pygeofeatures.landuse.worldwide.osm import load, cell_shares
    areas = load("region.osm.pbf", bbox=(west, south, east, north))      # polygons with a ``kind``
    shares = cell_shares(areas, h3_cells)                                # share of every cell's area by kind, ``unbuildable_share`` and the ``landuse`` class
    areas = pd.concat([areas, sea(coastline("region.osm.pbf"))])         # with the sea, on a coast

Global source: OpenStreetMap (``worldwide/osm``). National registries of protected areas are in ``regions/<country>/<registry>``; the global WDPA is not used (its licence
forbids redistribution).
"""
