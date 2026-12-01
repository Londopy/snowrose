"""A tiled deflate TIFF written by hand, and something to serve byte ranges of it."""

import struct
import zlib

import numpy as np

from socal_snow.hrrr import NotPublished


def make_tiff(a, tile, predictor=2, compression=8, magic=42, samples=1, sparse=(), pad=0):
    """tile is a side, or (width, height). Blocks numbered in sparse are left out, the way a writer
    skips a tile of nothing; pad puts that many bytes between the header and the offset arrays."""
    h, w = a.shape
    tw, th = (tile, tile) if isinstance(tile, int) else tile
    size = a.dtype.itemsize
    blocks = []
    for r in range(0, h, th):
        for c in range(0, w, tw):
            block = np.zeros((th, tw), a.dtype)
            part = a[r : r + th, c : c + tw]
            block[: part.shape[0], : part.shape[1]] = part
            if predictor == 2:
                block = np.concatenate([block[:, :1], np.diff(block, axis=1)], axis=1)
            blocks.append(b"" if len(blocks) in sparse else zlib.compress(block.astype(f"<u{size}").tobytes()))
    n = len(blocks)
    tags = [(256, 3, 1, w), (257, 3, 1, h), (258, 3, 1, 8 * size), (259, 3, 1, compression), (277, 3, 1, samples),
            (317, 3, 1, predictor), (322, 3, 1, tw), (323, 3, 1, th), (324, 4, n, None), (325, 4, n, None),
            (339, 3, 1, 1)]  # fmt: skip
    arrays_at = 8 + 2 + 12 * len(tags) + 4 + pad
    data_at = arrays_at + (8 * n if n > 1 else 0)
    offsets = [data_at + sum(len(b) for b in blocks[:i]) if blocks[i] else 0 for i in range(n)]
    counts = [len(b) for b in blocks]
    out = b"II" + struct.pack("<HI", magic, 8) + struct.pack("<H", len(tags))
    for tag, kind, count, value in tags:
        if tag in (324, 325):
            values = offsets if tag == 324 else counts
            value = values[0] if n == 1 else arrays_at + (0 if tag == 324 else 4 * n)
        out += struct.pack("<HHII", tag, kind, count, value)
    out += struct.pack("<I", 0) + bytes(pad)
    if n > 1:
        out += struct.pack(f"<{n}I", *offsets) + struct.pack(f"<{n}I", *counts)
    return out + b"".join(blocks)


class Served:
    """Stands in for hrrr.Http: byte ranges of files held in memory, with every request kept."""

    def __init__(self, files):
        self.files = files
        self.requests = []

    def get(self, url, start=None, end=None):
        self.requests.append((url, start, end))
        if url not in self.files:
            raise NotPublished(url)
        data = self.files[url]
        return data if start is None else data[start : None if end is None else end + 1]
