"""Reading a window of a remote NetCDF file over OPeNDAP, with numpy alone."""

import re

import numpy as np

# how each type is sent; 16-bit numbers go out as 32
SENT_AS = {"Int16": ">i4", "Int32": ">i4", "Float32": ">f4", "Float64": ">f8"}
DECLARED = re.compile(r"(\w+) (\w+)((?:\[\w+ = \d+\])+);")


def _window(part):
    first, last = part if isinstance(part, tuple) else (part, part)
    return f"%5B{first}:1:{last}%5D"


def _query(windows, plain):
    return ",".join(
        (name if name in plain else f"{name}.{name}") + "".join(_window(p) for p in parts) for name, parts in windows.items()
    )


def _size(part):
    return part[1] - part[0] + 1 if isinstance(part, tuple) else 1


def read(http, url, windows, plain=()):
    """Arrays by name. windows gives each variable an index or a (first, last) pair per dimension;
    plain names the ones the file holds as bare arrays, such as its time axis."""
    body = http.get(f"{url}.dods?{_query(windows, plain)}")
    head, found, data = body.partition(b"\nData:\n")
    if not found:
        raise OSError(f"{url}: not a data answer: {body[:200].decode('utf-8', 'replace')}")
    out, at = {}, 0
    for kind, name, dims in DECLARED.findall(head.decode("utf-8")):
        shape = tuple(int(n) for n in re.findall(r"= (\d+)", dims))
        if name not in windows or shape != tuple(_size(p) for p in windows[name]):
            raise OSError(f"{url}: asked for {windows.get(name)} of {name}, got shape {shape}")
        n, sent = int(np.prod(shape)), np.dtype(SENT_AS[kind])
        end = at + 8 + n * sent.itemsize
        if len(data) < end or np.frombuffer(data, ">u4", 2, at).tolist() != [n, n]:
            raise OSError(f"{url}: {name} is cut short or garbled")
        out[name] = np.frombuffer(data, sent, n, at + 8).astype(float).reshape(shape)
        at = end
    if set(out) != set(windows) or at != len(data):
        raise OSError(f"{url}: got {sorted(out)} in {len(data)} bytes, wanted {sorted(windows)}")
    return out


def packing(http, url, names):
    """Each variable's (scale, offset, missing value) as the file states them."""
    text = http.get(f"{url}.das").decode("utf-8")
    out = {}
    for name in names:
        block = re.search(rf"^    {name} \{{\n(.*?)^    \}}", text, re.S | re.M)
        if not block:
            raise OSError(f"{url}: has no {name}")
        stated = dict(re.findall(r"(\w+) ([-+.\dEe]+);", block.group(1)))
        out[name] = (float(stated.get("scale_factor", 1)), float(stated.get("add_offset", 0)), float(stated.get("_FillValue", "nan")))
    return out


def unpack(values, scale, offset, missing):
    return np.where(np.isclose(values, missing), np.nan, values * scale + offset)
