"""Writing files so a crash never leaves half of one behind."""
import os


def write_atomic(path, text):
    """Write text to path through a temp file in the same folder, then swap it in."""
    path = str(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
