from pygeofeatures import poi


def test_tag_query_returns_callable():
    q = poi.tag_query("amenity", "dentist")
    assert callable(q) and q.__name__ == "amenity_dentist"
