"""The hexagons a building touches (pygeofeatures...gba.cells)."""
import json

import h3
import numpy as np
import shapely
from pyproj import Transformer

from pygeofeatures.buildings.worldwide.gba import cells as C


def test_every_cell_a_footprint_touches(tmp_path, monkeypatch):
    lat, lon = h3.cell_to_latlng(h3.latlng_to_cell(40.4, -3.7, 11))
    x, y = Transformer.from_crs(4326, 3857, always_xy=True).transform(lon, lat)
    long, small = shapely.box(x - 2, y - 2, x + 150, y + 2), shapely.box(x + 5000, y, x + 5003, y + 3)
    f = tmp_path / "tile.geojson"
    rows = [json.dumps({"type": "Feature", "properties": {}, "geometry": shapely.geometry.mapping(g)}) for g in (long, small)]
    f.write_text('{\n"type": "FeatureCollection",\n"features": [\n' + ",\n".join(rows) + "\n]\n}\n")
    back = Transformer.from_crs(3857, 4326, always_xy=True)
    want = {h3.latlng_to_cell(*back.transform(px, py)[::-1], 11) for g in (long, small) for px in np.linspace(g.bounds[0], g.bounds[2], 400) for py in (g.bounds[1], g.bounds[3])}
    for size in (1 << 26, 300):          # in one piece and in many
        monkeypatch.setattr(C, "CHUNK", size)
        got = np.concatenate([C._piece((str(f), s, 11)) for s in range(0, f.stat().st_size, size)])
        assert {f"{int(c):x}" for c in got} == want
