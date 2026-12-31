"""Protected areas of Spain."""
from pygeofeatures.landuse.regions.spain import miteco


def test_area_without_sites_keeps_columns(monkeypatch, tmp_path):
    monkeypatch.setattr(miteco, "_read", lambda *args: [])
    monkeypatch.setattr(miteco, "cached", lambda url, path: path)
    out = miteco.load(None, data_dir=str(tmp_path))
    assert len(out) == 0 and {"kind", "layer", "name", "strict", "source_id", "geometry"} <= set(out.columns)
