"""Order of the places a key is read from."""
import json

import pytest

from pygeofeatures import api_keys


@pytest.fixture
def files(monkeypatch, tmp_path):
    """Two key files: the standard one and one named by ``API_KEYS_FILE``; no other variable set."""
    standard, other = tmp_path / "standard.json", tmp_path / "other.json"
    standard.write_text(json.dumps({"a": "standard", "b": "only", "empty": ""}))
    other.write_text(json.dumps({"a": "other"}))
    for v in api_keys.FILE_ENV_VARS:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(api_keys, "STANDARD_PATH", standard)
    return other


def test_order(files, monkeypatch):
    assert api_keys.resolve_api_key("a") == "standard"
    monkeypatch.setenv("API_KEYS_FILE", str(files))
    assert api_keys.resolve_api_key("a") == "other" and api_keys.resolve_api_key("b") == "only"
    monkeypatch.setenv("A_KEY", "env")
    assert api_keys.resolve_api_key("a", "A_KEY") == "env"
    assert api_keys.resolve_api_key("a", "A_KEY", "given") == "given"


def test_missing_or_broken(files, monkeypatch, tmp_path):
    assert api_keys.resolve_api_key("empty") is None and api_keys.resolve_api_key("none") is None
    (tmp_path / "bad.json").write_text("{")
    monkeypatch.setenv("API_KEYS_FILE", str(tmp_path / "bad.json"))
    assert api_keys.resolve_api_key("a") == "standard"


def test_save_keeps_the_others(files):
    path = api_keys.save_api_key("c", "new")
    assert json.loads(path.read_text())["b"] == "only" and api_keys.resolve_api_key("c") == "new"
    assert path.stat().st_mode & 0o077 == 0
