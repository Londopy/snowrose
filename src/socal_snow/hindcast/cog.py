"""Read a window of a tiled, deflate-compressed TIFF over HTTP, one range request per tile.

Sentinel-2 scenes on AWS are all laid out this one way, so that is all this reads: little-endian
classic TIFF, one unsigned 8 or 16 bit sample, deflate, with or without horizontal differencing.
Anything else is refused by name.
"""

import struct
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

HEAD_BYTES = 16384
PARALLEL = 6  # tiles fetched at once; the wait is all network
SHORT, LONG = 3, 4
TAGS = {256: "width", 257: "height", 258: "bits", 259: "compression", 277: "samples", 317: "predictor",
        322: "tile_w", 323: "tile_h", 324: "offsets", 325: "counts", 339: "sample_format"}  # fmt: skip
DEFLATE = 8


@dataclass(frozen=True)
class Layout:
    width: int
    height: int
    tile_w: int
    tile_h: int
    offsets: tuple
    counts: tuple
    dtype: str
    predictor: int


def _span(http, url, head, start, size):
    if start + size <= len(head):
        return head[start : start + size]
    return http.get(url, start, start + size - 1)


def _values(http, url, head, kind, count, field):
    if kind not in (SHORT, LONG):
        raise ValueError(f"{url}: a TIFF tag of type {kind}, expected whole numbers")
    code, size = ("H", 2) if kind == SHORT else ("I", 4)
    raw = field if count * size <= 4 else _span(http, url, head, struct.unpack("<I", field)[0], count * size)
    return struct.unpack(f"<{count}{code}", raw[: count * size])


def read_layout(http, url):
    """Where the tiles of a file are, from its header."""
    head = http.get(url, 0, HEAD_BYTES - 1)
    if head[:2] != b"II" or len(head) < 8:
        raise ValueError(f"{url}: not a little-endian TIFF")
    magic, ifd = struct.unpack("<HI", head[2:8])
    if magic == 43:
        raise ValueError(f"{url}: BigTIFF, which this reader does not read")
    if magic != 42:
        raise ValueError(f"{url}: not a little-endian TIFF")
    (n,) = struct.unpack("<H", _span(http, url, head, ifd, 2))
    entries = _span(http, url, head, ifd + 2, 12 * n)
    found = {"samples": (1,), "predictor": (1,), "sample_format": (1,)}
    for i in range(n):
        tag, kind, count = struct.unpack("<HHI", entries[12 * i : 12 * i + 8])
        if tag in TAGS:
            found[TAGS[tag]] = _values(http, url, head, kind, count, entries[12 * i + 8 : 12 * i + 12])
    if "tile_w" not in found or "offsets" not in found:
        raise ValueError(f"{url}: not tiled")
    one = {k: v[0] for k, v in found.items() if k not in ("offsets", "counts")}
    if one["compression"] != DEFLATE:
        raise ValueError(f"{url}: compression {one['compression']}, expected deflate ({DEFLATE})")
    if one["samples"] != 1:
        raise ValueError(f"{url}: {one['samples']} samples per pixel, expected 1")
    if one["bits"] not in (8, 16) or one["sample_format"] != 1 or one["predictor"] not in (1, 2):
        raise ValueError(
            f"{url}: {one['bits']}-bit samples of format {one['sample_format']} with predictor "
            f"{one['predictor']}, expected unsigned 8 or 16 bit with predictor 1 or 2"
        )
    return Layout(one["width"], one["height"], one["tile_w"], one["tile_h"], found["offsets"], found["counts"],
                  f"<u{one['bits'] // 8}", one["predictor"])  # fmt: skip


def _tile(http, url, layout, index):
    count = layout.counts[index]
    if count == 0:
        return np.zeros((layout.tile_h, layout.tile_w), layout.dtype)
    start = layout.offsets[index]
    raw = zlib.decompress(http.get(url, start, start + count - 1))
    block = np.frombuffer(raw, layout.dtype).reshape(layout.tile_h, layout.tile_w)
    # predictor 2 stores each sample as its difference from the one to its left
    return np.cumsum(block, axis=1, dtype=layout.dtype) if layout.predictor == 2 else block


def read_window(http, url, layout, rows, cols):
    """The pixels in rows[0]:rows[1], cols[0]:cols[1]."""
    (r0, r1), (c0, c1) = rows, cols
    if not (0 <= r0 < r1 <= layout.height and 0 <= c0 < c1 <= layout.width):
        raise ValueError(f"{url}: window rows {rows}, cols {cols} is not inside {layout.height} x {layout.width}")
    th, tw = layout.tile_h, layout.tile_w
    across = -(-layout.width // tw)
    out = np.empty((r1 - r0, c1 - c0), layout.dtype)
    wanted = [(tr, tc) for tr in range(r0 // th, (r1 - 1) // th + 1) for tc in range(c0 // tw, (c1 - 1) // tw + 1)]
    with ThreadPoolExecutor(max_workers=min(len(wanted), PARALLEL)) as pool:
        blocks = list(pool.map(lambda t: _tile(http, url, layout, t[0] * across + t[1]), wanted))
    for (tr, tc), block in zip(wanted, blocks):
        top, left = tr * th, tc * tw
        ra, rb = max(r0, top), min(r1, top + th)
        ca, cb = max(c0, left), min(c1, left + tw)
        out[ra - r0 : rb - r0, ca - c0 : cb - c0] = block[ra - top : rb - top, ca - left : cb - left]
    return out
