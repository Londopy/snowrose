from socal_snow import outlook
from socal_snow.times import parse_time


def test_a_block_starts_on_its_multiple_of_hours():
    assert outlook.block_start(parse_time("2026-12-09T13:00Z"), 12) == parse_time("2026-12-09T12:00Z")
    assert outlook.block_start(parse_time("2026-12-09T11:00Z"), 12) == parse_time("2026-12-09T00:00Z")
    assert outlook.block_start(parse_time("2026-12-09T12:00Z"), 12) == parse_time("2026-12-09T12:00Z")
    assert outlook.block_start(parse_time("2026-12-09T17:00Z"), 6) == parse_time("2026-12-09T12:00Z")
