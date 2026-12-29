"""Tests marked ``live`` ask the real servers: they run only with ``PTLOS_LIVE_TESTS=1``."""
import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.environ.get("PTLOS_LIVE_TESTS") != "1":
        skip = pytest.mark.skip(reason="live test (PTLOS_LIVE_TESTS=1)")
        for item in items:
            if item.get_closest_marker("live"):
                item.add_marker(skip)
