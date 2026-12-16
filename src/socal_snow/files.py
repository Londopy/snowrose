"""Writing files so a crash never leaves half of one behind."""
import os
from contextlib import contextmanager


@contextmanager
def replacing(path, mode="w", **kw):
    """An open temp file in path's folder that takes path's place once the block ends well."""
    path = str(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, mode, **kw) as f:
            yield f
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write_atomic(path, text):
    """Write text to path through a temp file in the same folder, then swap it in."""
    with replacing(path, encoding="utf-8", newline="\n") as f:
        f.write(text)
