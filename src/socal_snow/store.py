"""Where a run keeps things: daily state snapshots, the published hour files and the status file."""

import json
import os

from socal_snowpack.state import load_state, save_state

from .config import NOTICE
from .files import write_atomic
from .times import format_time, parse_time


def _state_dir(data_dir, area):
    return os.path.join(str(data_dir), "state", area)


def save_snapshot(data_dir, area, valid, state, stamp):
    """Keep the state at a 00Z and point latest.json at it."""
    name = f"{valid:%Y-%m-%d}.npz"
    folder = _state_dir(data_dir, area)
    os.makedirs(folder, exist_ok=True)
    save_state(state, os.path.join(folder, name))
    pointer = {"notice": NOTICE, "valid": format_time(valid), "file": name, "model": stamp}
    write_atomic(os.path.join(folder, "latest.json"), json.dumps(pointer, indent=1) + "\n")


def load_snapshot(data_dir, area, stamp):
    """The newest snapshot's (valid, state), or None if there is none made by this model stamp."""
    folder = _state_dir(data_dir, area)
    pointer_path = os.path.join(folder, "latest.json")
    if not os.path.exists(pointer_path):
        return None
    with open(pointer_path, encoding="utf-8") as f:
        pointer = json.load(f)
    path = os.path.join(folder, pointer["file"])
    if pointer["model"] != stamp or not os.path.exists(path):
        return None
    return parse_time(pointer["valid"]), load_state(path)


def hour_path(data_dir, area, valid):
    return os.path.join(str(data_dir), "out", area, f"{valid:%Y-%m-%d}", f"{valid:%H}.json")


def write_hour(data_dir, area, record):
    """Publish one hour's record. An hour already published is never rewritten; returns whether it wrote."""
    path = hour_path(data_dir, area, parse_time(record["valid"]))
    if os.path.exists(path):
        return False
    text = json.dumps(record, separators=(",", ":")) + "\n"
    write_atomic(path, text)
    latest = os.path.join(str(data_dir), "out", area, "latest.json")
    newest = None
    if os.path.exists(latest):
        with open(latest, encoding="utf-8") as f:
            newest = json.load(f)["valid"]
    if newest is None or record["valid"] >= newest:
        write_atomic(latest, text)
    return True


def write_status(data_dir, status):
    """Record an area's last run in status.json, next to the other areas'."""
    path = os.path.join(str(data_dir), "status.json")
    doc = {"areas": {}}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    doc["notice"] = NOTICE
    doc["areas"][status["area"]] = status
    write_atomic(path, json.dumps(doc, indent=1, sort_keys=True) + "\n")
