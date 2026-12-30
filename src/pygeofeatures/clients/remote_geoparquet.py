"""Rows of a GeoParquet file on a web server that touch a bounding box, read with HTTP byte ranges (the file itself is never downloaded).

Technical aspects:
    A GeoParquet file sorted in space carries, for every row group, the smallest and largest value of its ``bbox`` columns
    (``bbox.xmin`` ... in the file's own CRS). :func:`read_bbox` reads the footer, keeps the row groups whose box meets the area, reads only
    the wanted columns of those, and drops the rows outside. An area of a few km2 costs about 1-10 MB of a file of 0.5 GB.
    :class:`HttpRangeFile` is the file object behind it; it waits ``pause`` seconds between requests and counts the bytes it read.
"""
from __future__ import annotations
from typing import Any

import io
import time
from typing import List, Mapping, Optional, Sequence

import geopandas as gpd
import pandas as pd

BBOX_COLUMNS = ("bbox.xmin", "bbox.ymin", "bbox.xmax", "bbox.ymax")


class RemoteFileError(RuntimeError):
    """The server did not answer a byte-range request with the asked bytes."""


class HttpRangeFile(io.RawIOBase):
    """A read-only, seekable file over HTTP byte ranges.

    Args:
        url: Address of the file.
        pause: Seconds between two requests.
        tries: Attempts per request (waiting longer each time).
        block: Smallest range asked; small neighbouring reads (the footer) are answered from it.
    """

    def __init__(self, url: str, pause: float = 0.5, tries: int = 4, block: int = 1 << 18):
        import requests

        self.url, self.pause, self.tries, self.block = url, pause, tries, block
        self._session = requests.Session()
        self._last = 0.0
        self._pos = 0
        self._buf, self._buf_start = b"", 0
        self.bytes_read = 0
        self.size = 0
        self.size = self._range(0, 0, first=True)

    def _range(self, start: int, stop: int, first: bool = False):
        """Bytes ``start..stop`` (inclusive); with ``first`` the size of the file."""
        import requests

        error = "no answer"
        for k in range(self.tries):
            time.sleep(max(0.0, self._last + self.pause * (1 + 3 * k) - time.monotonic()))
            try:
                r = self._session.get(self.url, headers={"Range": f"bytes={start}-{stop}"}, timeout=120, stream=True)
                self._last = time.monotonic()
                if r.status_code == 206:
                    total = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                    data = r.content
                    self.bytes_read += len(data)
                    return total if first else data
                r.close()
                error = f"HTTP {r.status_code}"
                if r.status_code == 404:
                    raise FileNotFoundError(self.url)
                if r.status_code in (200, 401, 403, 416):   # no ranges, or refused: asking again changes nothing
                    break
            except requests.RequestException as e:
                self._last = time.monotonic()
                error = type(e).__name__
        raise RemoteFileError(f"{self.url}: {error} for bytes {start}-{stop}")

    def readable(self) -> bool:
        """Always true."""
        return True

    def seekable(self) -> bool:
        """Always true."""
        return True

    def tell(self) -> int:
        """Current position."""
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        """Move the position (no request)."""
        self._pos = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self._pos, io.SEEK_END: self.size}[whence]
        return self._pos

    def read(self, n: int = -1) -> bytes:
        """``n`` bytes from the position (all the rest when negative)."""
        n = self.size - self._pos if n is None or n < 0 else min(n, self.size - self._pos)
        if n <= 0:
            return b""
        a = self._pos - self._buf_start
        if not (0 <= a and a + n <= len(self._buf)):
            start = self._pos
            if n < self.block:   # a small read: take a whole block, ending at the end of the file for the footer
                start = max(0, min(self._pos, self.size - self.block))
            stop = min(self.size, max(self._pos + n, start + (self.block if n < self.block else 0))) - 1
            self._buf, self._buf_start = self._range(start, stop), start
            a = self._pos - start
        self._pos += n
        return self._buf[a:a + n]

    def readinto(self, b: Any) -> int:
        """Fill ``b`` from the position."""
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)


def row_groups_in_bbox(metadata: Any, bbox: Sequence[float]) -> List[int]:
    """Row groups of a parquet file whose ``bbox`` statistics meet ``bbox`` (a group without statistics is kept).

    Args:
        metadata: ``pyarrow.parquet.FileMetaData``.
        bbox: west, south, east, north in the CRS of the file.

    Returns:
        The row group numbers.
    """
    w, s, e, n = bbox
    out = []
    for g in range(metadata.num_row_groups):
        rg = metadata.row_group(g)
        cols = {rg.column(i).path_in_schema: rg.column(i).statistics for i in range(rg.num_columns) if rg.column(i).path_in_schema in BBOX_COLUMNS}
        st = [cols.get(c) for c in BBOX_COLUMNS]
        if any(x is None or not x.has_min_max for x in st) or not (st[0].min > e or st[2].max < w or st[1].min > n or st[3].max < s):
            out.append(g)
    return out


def _may_hold(row_group, only: Mapping[str, Sequence[str]]) -> bool:
    """Whether the statistics of a row group allow rows with the wanted values of ``only`` (true without statistics)."""
    for i in range(row_group.num_columns):
        c = row_group.column(i)
        st = c.statistics if c.path_in_schema in only else None
        if st is not None and st.has_min_max and not any(st.min <= v <= st.max for v in only[c.path_in_schema]):
            return False
    return True


def read_bbox(source: Any, bbox: Sequence[float], columns: Sequence[str], crs: Any, max_mb: Optional[float] = None,
              only: Optional[Mapping[str, Sequence[str]]] = None) -> gpd.GeoDataFrame:
    """The rows of one GeoParquet file whose box meets ``bbox``.

    Args:
        source: Address of the file, or an open binary file (tests).
        bbox: west, south, east, north in the CRS of the file.
        columns: Columns to read besides ``geometry`` (WKB) and ``bbox``.
        crs: CRS of the file.
        max_mb: Refuse (``ValueError``) when the row groups to read are larger than this, uncompressed.
        only: Wanted values of text columns (``{"country": ["AM"]}``); the geometry of a row group is fetched only when one of its rows has them.

    Returns:
        GeoDataFrame in ``crs``; empty (with the columns) when nothing is there. ``attrs["bytes_read"]`` says what it cost.
    """
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    f = HttpRangeFile(source) if isinstance(source, str) else source
    p = pq.ParquetFile(f, pre_buffer=True)
    only = dict(only or {})
    groups = [g for g in row_groups_in_bbox(p.metadata, bbox) if _may_hold(p.metadata.row_group(g), only)]
    size = sum(p.metadata.row_group(g).total_byte_size for g in groups) / 1e6
    if max_mb is not None and size > max_mb:
        raise ValueError(f"{size:.0f} MB to read for this area, over the limit of {max_mb} MB: use a smaller area")
    parts = []
    w, s, e, n = bbox
    for g in groups:
        t = p.read_row_group(g, columns=[*only, "bbox"])
        b = t.column("bbox").combine_chunks()
        x0, y0, x1, y1 = (pc.struct_field(b, k) for k in ("xmin", "ymin", "xmax", "ymax"))
        keep = pc.and_(pc.and_(pc.less_equal(x0, e), pc.greater_equal(x1, w)), pc.and_(pc.less_equal(y0, n), pc.greater_equal(y1, s)))
        for c, values in only.items():
            keep = pc.and_(keep, pc.is_in(t.column(c).combine_chunks(), value_set=pa.array(list(values))))
        if pc.any(keep).as_py():
            parts.append(p.read_row_group(g, columns=[*columns, "geometry"]).filter(keep).to_pandas())
    if parts:
        d = pd.concat(parts, ignore_index=True)
    else:
        d = pd.DataFrame({c: pd.Series(dtype=object) for c in [*columns, "geometry"]})
    out = gpd.GeoDataFrame(d.drop(columns="geometry"), geometry=gpd.GeoSeries.from_wkb(d["geometry"]) if len(d) else [], crs=crs)
    out.attrs["bytes_read"] = getattr(f, "bytes_read", 0)
    return out


__all__ = ["RemoteFileError", "HttpRangeFile", "row_groups_in_bbox", "read_bbox"]
