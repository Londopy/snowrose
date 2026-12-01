"""Settings for the ingest, and the stamp that says which model made a file."""
import dataclasses
import hashlib
import json
import os
from importlib import metadata

from socal_snowpack import params as model_params
from socal_snowpack.peaks import in_area

from .times import parse_time

NOTICE = "Experimental model run. Not validated against field observations. Not an avalanche forecast."
DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.toml")


def load_config(path=None):
    return model_params.load_params(path or DEFAULT)


def season_start(cfg):
    return parse_time(cfg.season.start)


def area_names(cfg):
    """The configured areas' short names, in config order."""
    return list(dataclasses.asdict(cfg.areas))


def area_peaks(cfg, area):
    """The peak tuples of one configured area."""
    names = dataclasses.asdict(cfg.areas)
    if area not in names:
        raise ValueError(f"no area named {area!r}; known areas: {sorted(names)}")
    return in_area(names[area])


def _model_commit():
    dist = metadata.distribution("socal-snowpack")
    url = dist.read_text("direct_url.json")
    commit = json.loads(url).get("vcs_info", {}).get("commit_id") if url else None
    return commit[:12] if commit else dist.version


def _digest(paths):
    h = hashlib.sha256()
    for path in paths:
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:12]


def _ingest_files():
    """Everything in this package that shapes an output, bar the config: code and the zone and cell tables."""
    here = os.path.dirname(os.path.abspath(__file__))
    found = []
    for folder, folders, names in os.walk(here):
        # hindcast/ checks past winters and has no part in what the hourly job publishes
        folders[:] = [f for f in folders if f not in ("__pycache__", "hindcast")]
        found += [os.path.join(folder, n) for n in names]
    found.remove(DEFAULT)
    # the same order on every platform, so the stamp is too
    return sorted(found, key=lambda p: os.path.relpath(p, here).replace(os.sep, "/"))


def model_stamp(params_path=None, config_path=None):
    """Which model, parameters and ingest produced an output. A change here means past state can't be reused."""
    return {
        "socal_snowpack": _model_commit(),
        "socal_snow": metadata.version("socal-snow"),
        "params": _digest([params_path or model_params.DEFAULT]),
        "ingest": _digest(_ingest_files() + [config_path or DEFAULT]),
    }
