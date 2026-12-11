"""Where a run keeps things: daily state snapshots, the published hour files and the status file."""

import json
import os
from datetime import timedelta

from socal_snowpack.state import load_state, save_state

from .config import NOTICE
from .files import write_atomic
from .outlook import block_start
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


def _hour_path(data_dir, top, area, valid):
    return os.path.join(str(data_dir), top, area, f"{valid:%Y-%m-%d}", f"{valid:%H}.json")


def hour_path(data_dir, area, valid):
    return _hour_path(data_dir, "out", area, valid)


def _write_hour(data_dir, top, area, record):
    path = _hour_path(data_dir, top, area, parse_time(record["valid"]))
    if os.path.exists(path):
        return False
    text = json.dumps(record, separators=(",", ":")) + "\n"
    write_atomic(path, text)
    latest = os.path.join(str(data_dir), top, area, "latest.json")
    newest = None
    if os.path.exists(latest):
        with open(latest, encoding="utf-8") as f:
            newest = json.load(f)["valid"]
    if newest is None or record["valid"] >= newest:
        write_atomic(latest, text)
    return True


def write_hour(data_dir, area, record):
    """Publish one hour's record. An hour already published is never rewritten; returns whether it wrote."""
    return _write_hour(data_dir, "out", area, record)


def write_ensemble_hour(data_dir, area, record):
    """Publish how far the ensemble agreed at one hour, under the same rule as write_hour."""
    return _write_hour(data_dir, "ensemble", area, record)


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


def _load(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _dump(doc):
    return json.dumps(doc, separators=(",", ":")) + "\n"


def read_hours(data_dir, area, first, last):
    """The published records with first <= valid <= last, oldest first. An hour never published is skipped."""
    found = []
    valid = first
    while valid <= last:
        record = _load(hour_path(data_dir, area, valid))
        if record:
            found.append(record)
        valid += timedelta(hours=1)
    return found


def read_latest(data_dir, area):
    """The newest published hour record, or None before the first."""
    return _load(os.path.join(str(data_dir), "out", area, "latest.json"))


def write_index_hour(data_dir, area, record):
    """Log the danger index at one hour, under the same rule as write_hour."""
    return _write_hour(data_dir, "index", area, record)


def read_ensemble_latest(data_dir, area):
    """The newest published ensemble hour, or None before the first."""
    return _load(os.path.join(str(data_dir), "ensemble", area, "latest.json"))


def read_ensemble_outlook(data_dir, area):
    return _load(os.path.join(str(data_dir), "ensemble", area, "outlook.json"))


def write_ensemble_outlook(data_dir, area, doc):
    write_atomic(os.path.join(str(data_dir), "ensemble", area, "outlook.json"), _dump(doc))


def write_overview(data_dir, doc):
    write_atomic(os.path.join(str(data_dir), "overview.json"), _dump(doc))


def _day_path(data_dir, area, day):
    return os.path.join(str(data_dir), "days", area, f"{day}.json")


def read_day(data_dir, area, day):
    """A local day's file, or None if it has not been written."""
    return _load(_day_path(data_dir, area, day))


def write_day(data_dir, area, doc):
    write_atomic(_day_path(data_dir, area, doc["day"]), _dump(doc))


def read_outlook(data_dir, area):
    """The newest outlook, or None before the first."""
    return _load(os.path.join(str(data_dir), "outlook", area, "latest.json"))


def write_outlook(data_dir, area, doc, block_h, min_h):
    """Publish an outlook as the latest. The first one of at least min_h forecast hours issued in
    each block of block_h UTC hours is also kept under its issue time and listed in index.json;
    returns whether this one was."""
    folder = os.path.join(str(data_dir), "outlook", area)
    text = _dump(doc)
    index_path = os.path.join(folder, "index.json")
    index = _load(index_path) or {"notice": NOTICE, "area": area, "issued": []}
    issued = parse_time(doc["issued"])
    taken = any(block_start(parse_time(kept), block_h) == block_start(issued, block_h) for kept in index["issued"])
    keep = doc["hours"] >= min_h and not taken
    if keep:
        write_atomic(os.path.join(folder, f"{issued:%Y-%m-%d}", f"{issued:%H}.json"), text)
        index["issued"] = sorted([*index["issued"], doc["issued"]])
        write_atomic(index_path, json.dumps(index, indent=1) + "\n")
    # last, because a rerun that finds this outlook in latest.json does not make it again
    write_atomic(os.path.join(folder, "latest.json"), text)
    return keep
