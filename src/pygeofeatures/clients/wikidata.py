"""Cached SPARQL queries to the Wikidata query service.

Usage rules: https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual#Query_limits
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional, Union

import requests

from ..cache import folder

ENDPOINT = "https://query.wikidata.org/sparql"
USER_AGENT = "pygeofeatures/0.1 (https://github.com/CityScope/pyGeoFeatures)"
_RETRY_STATUS = (429, 500, 502, 503, 504)


class SparqlClient:
    """Runs queries one at a time, spaced and retried, and keeps the answers on disk."""

    def __init__(self, cache_dir: Optional[Union[str, Path]] = None, min_interval_s: float = 0.5, retries: int = 4, timeout_s: float = 90) -> None:
        """Args:
            cache_dir: Folder of the answers; None = ``pygeofeatures/wikidata`` of the shared cache.
            min_interval_s: Least time between two calls, in seconds.
            retries: Attempts after the first one.
            timeout_s: Time limit of a call, in seconds.
        """
        self.cache_dir = cache_dir
        self.min_interval_s = min_interval_s
        self.retries = retries
        self.timeout_s = timeout_s
        self._last = 0.0

    def query(self, sparql: str) -> list[dict]:
        """The rows of a query.

        Args:
            sparql: A ``SELECT`` query.

        Returns:
            One ``{variable: value}`` per row, values as text; unbound variables are absent.

        Raises:
            requests.HTTPError: The service refuses the query or keeps failing.
        """
        file = folder("wikidata", self.cache_dir) / f"{hashlib.sha1(sparql.encode()).hexdigest()[:20]}.json"
        if file.is_file():
            return json.loads(file.read_text(encoding="utf-8"))
        answer = self._send(sparql)
        rows = [{k: v["value"] for k, v in row.items()} for row in answer["results"]["bindings"]]
        part = file.with_suffix(f".{os.getpid()}.part")
        part.write_text(json.dumps(rows), encoding="utf-8")
        part.replace(file)
        return rows

    def _send(self, sparql: str) -> dict:
        """One POST with back-off."""
        for attempt in range(self.retries + 1):
            time.sleep(max(0.0, self._last + self.min_interval_s - time.monotonic()))
            last = attempt == self.retries
            wait = 2.0 ** (attempt + 1)
            try:
                response = requests.post(ENDPOINT, data={"query": sparql, "format": "json"}, headers={"User-Agent": USER_AGENT}, timeout=self.timeout_s)
            except (requests.ConnectionError, requests.Timeout):
                if last:
                    raise
            else:
                if response.status_code not in _RETRY_STATUS or last:
                    response.raise_for_status()
                    return response.json()
                wait = max(wait, float(response.headers.get("Retry-After") or 0))
            finally:
                self._last = time.monotonic()
            time.sleep(wait)
        raise AssertionError("unreachable")
