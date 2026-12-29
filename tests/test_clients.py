"""Download clients shared by the sources, with no network."""
from pygeofeatures.clients import gisco


def test_eurostat_codes():
    assert gisco.to_eurostat("GR") == "EL"
    assert gisco.to_eurostat("es") == "ES"
