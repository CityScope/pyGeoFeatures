"""Polite HTTP for open statistical services: at least half a second between two requests to one host, back-off on 429 / 5xx, no HTML taken for data."""
from __future__ import annotations
from typing import Any, Union

import io
import time
import zipfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests

PAUSE_S = 0.5
#: hosts that stop answering (403) after a few quick requests
HOST_PAUSE_S = {"build.nisra.gov.uk": 6.0}
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) python-requests"}
_last: dict[str, float] = {}
_session = requests.Session()


def request(url: str, params: Optional[Union[dict, list]] = None, *, method: str = "GET", json: Any = None, headers: Optional[dict] = None, timeout: int = 180, tries: int = 4,
            stream: bool = False) -> requests.Response:
    """One request with a pause per host and retries on 429, 5xx and dropped connections.

    Args:
        url: Address.
        params: Query parameters.
        method: ``GET``, ``POST`` or ``HEAD``.
        json: JSON body.
        headers: Extra headers.
        timeout: Seconds per attempt.
        tries: Attempts.
        stream: Do not read the body.

    Returns:
        The response (status 2xx).

    Raises:
        requests.RequestException: When every attempt failed, or at once on another 4xx status.
    """
    host = urlparse(url).netloc
    error: Optional[Exception] = None
    for attempt in range(tries):
        wait = _last.get(host, 0) + HOST_PAUSE_S.get(host, PAUSE_S) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            r = _session.request(method, url, params=params, json=json, headers={**HEADERS, **(headers or {})}, timeout=timeout, stream=stream)
            _last[host] = time.monotonic()
            if r.status_code == 429 or r.status_code >= 500:
                error = requests.HTTPError(f"{r.status_code} for {r.url}", response=r)
            else:
                r.raise_for_status()
                return r
        except (requests.ConnectionError, requests.Timeout) as exc:
            error = exc
        if attempt < tries - 1:
            time.sleep(2 * 2 ** attempt)
    raise error  # type: ignore[misc]


def cached(url: str, path: Path, params: Optional[Union[dict, list]] = None, *, expect: Optional[bytes] = None, **kwargs: Any) -> Path:
    """Save the answer of :func:`request` at ``path`` once; an HTML page (or a file without the ``expect`` first bytes) is refused.

    Args:
        url: Address.
        path: Destination; returned at once when it exists.
        params: Query parameters.
        expect: First bytes the file must have (``b"PK"`` for a zip or xlsx).
        **kwargs: Passed to :func:`request`.

    Returns:
        ``path``.

    Raises:
        RuntimeError: When the answer is a web page or has other first bytes.
    """
    path = Path(path)
    if path.is_file():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with request(url, params, stream=True, **kwargs) as r:
        if "text/html" in r.headers.get("Content-Type", ""):
            raise RuntimeError(f"{url} answered with a web page, not data")
        with part.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    if expect:
        with part.open("rb") as f:
            head = f.read(len(expect))
        if head != expect:
            part.unlink()
            raise RuntimeError(f"{url}: unexpected content ({head!r})")
    part.rename(path)
    return path


class RemoteFile(io.RawIOBase):
    """A file on a server that answers byte ranges, readable as a local one (``zipfile`` then transfers only the members it opens)."""

    def __init__(self, url: str) -> None:
        super().__init__()
        r = request(url, headers={"Range": "bytes=0-0"}, stream=True)
        size = r.headers.get("Content-Range")
        r.close()
        if r.status_code != 206 or not size:
            raise RuntimeError(f"{url} does not answer byte ranges")
        self.url, self.size, self.pos, self.transferred = r.url, int(size.rsplit("/", 1)[1]), 0, 0

    def seekable(self) -> bool:
        """True."""
        return True

    def readable(self) -> bool:
        """True."""
        return True

    def tell(self) -> int:
        """Current position."""
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        """Move the position (``io`` whence codes) without a request."""
        self.pos = offset + (0 if whence == 0 else self.pos if whence == 1 else self.size)
        return self.pos

    def readinto(self, buffer: Any) -> int:
        """Fill ``buffer`` with one byte-range request; returns the bytes read."""
        n = min(len(buffer), self.size - self.pos)
        if n <= 0:
            return 0
        data = request(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"}).content[:n]
        buffer[: len(data)] = data
        self.pos += len(data)
        self.transferred += len(data)
        return len(data)


def remote_zip(url: str, block: int = 1 << 16) -> zipfile.ZipFile:
    """A zip on a server opened by byte ranges: listing it costs its directory, reading a member costs that member."""
    return zipfile.ZipFile(io.BufferedReader(RemoteFile(url), block))
