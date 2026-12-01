import re

import pytest
import socal_snowpack.params

from socal_snow import config, times


def test_baldy_area_has_its_seven_peaks():
    peaks = config.area_peaks(config.load_config(), "baldy")
    assert len(peaks) == 7
    assert peaks[0][0] == "baldy"


def test_unknown_area_names_the_known_ones():
    with pytest.raises(ValueError, match="baldy"):
        config.area_peaks(config.load_config(), "tahoe")


def test_config_values_are_named():
    cfg = config.load_config()
    assert cfg.forcing.melt_depth_m == 250.0
    assert cfg.hrrr.grid == [1059, 1799]
    assert config.season_start(cfg).isoformat() == "2026-11-01T00:00:00+00:00"


def test_model_stamp_follows_the_params_file(tmp_path):
    stamp = config.model_stamp()
    assert re.fullmatch(r"[0-9a-f]{12}", stamp["params"])
    assert stamp["socal_snow"] == "0.1.0"
    assert stamp["socal_snowpack"]
    changed = tmp_path / "params.toml"
    changed.write_bytes(open(socal_snowpack.params.DEFAULT, "rb").read() + b"\n")
    assert config.model_stamp(str(changed))["params"] != stamp["params"]


def test_times_round_trip():
    t = times.parse_time("2026-12-01T05:00Z")
    assert t.tzinfo is not None and t.hour == 5
    assert times.format_time(t) == "2026-12-01T05:00Z"


def test_model_stamp_follows_the_ingest_config(tmp_path):
    changed = tmp_path / "config.toml"
    changed.write_bytes(open(config.DEFAULT, "rb").read().replace(b"melt_depth_m = 250.0", b"melt_depth_m = 300.0"))
    assert config.model_stamp(config_path=str(changed))["ingest"] != config.model_stamp()["ingest"]
