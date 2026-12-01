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


def model_stamp(params_path=None):
    """Which model and parameters produced an output. A change here means past state can't be reused."""
    with open(params_path or model_params.DEFAULT, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()[:12]
    return {"socal_snowpack": _model_commit(), "socal_snow": metadata.version("socal-snow"), "params": digest}
