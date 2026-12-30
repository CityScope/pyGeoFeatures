import json

from pygeofeatures.hazards.worldwide.usgs import loader
from pygeofeatures.schema import validate

QUAKE = {"id": "us1", "properties": {"time": 86_400_000, "mag": 4.5, "magType": "mb", "place": "here", "type": "earthquake", "tsunami": 0},
         "geometry": {"coordinates": [0.5, 0.5, 10.0]}}


def test_earthquakes(tmp_path, monkeypatch):
    asked = []

    def fake(url, path, params, **kwargs):
        asked.append(params)
        path.write_text(json.dumps({"features": [QUAKE]}))
        return path

    monkeypatch.setattr(loader, "cached", fake)
    found = loader.earthquakes((0, 0, 1, 1), min_magnitude=4, cache_dir=tmp_path)
    assert found.loc[0, "time"] == "1970-01-02T00:00:00Z" and found.loc[0, "depth_km"] == 10
    assert validate(found.drop(columns="geometry")).is_empty()
    assert asked[0]["minmagnitude"] == 4 and asked[0]["maxlatitude"] == 1 and len(asked) == 1
