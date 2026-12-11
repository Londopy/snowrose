from datetime import datetime, timedelta, timezone

import pytest

from socal_snow.feed import Feed

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)


class Source:
    def __init__(self, fail_at=None):
        self.asked, self.fail_at = [], fail_at

    def __call__(self, valid):
        self.asked.append(valid)
        if valid == self.fail_at:
            raise OSError("example.test: HTTP 503, after 3 tries")
        return {"baldy": ("baldy", valid), "crest": ("crest", valid)}


def test_areas_share_one_download():
    source = Source()
    with Feed(source, ahead=1, last=T0) as feed:
        assert feed.row("baldy", T0) == ("baldy", T0)
        assert feed.row("crest", T0) == ("crest", T0)
    assert source.asked == [T0]


def test_reads_ahead_but_not_past_the_last_hour():
    source = Source()
    with Feed(source, ahead=4, last=T0 + 2 * HOUR) as feed:
        feed.row("baldy", T0)
        feed.row("baldy", T0 + 2 * HOUR)
    assert sorted(source.asked) == [T0, T0 + HOUR, T0 + 2 * HOUR]


def test_a_failure_ahead_is_raised_only_when_its_hour_is_asked_for():
    with Feed(Source(fail_at=T0 + HOUR), ahead=2, last=T0 + HOUR) as feed:
        assert feed.row("baldy", T0) == ("baldy", T0)
        with pytest.raises(OSError, match="503"):
            feed.row("baldy", T0 + HOUR)


def test_an_hour_nobody_has_is_none():
    asked = []
    with Feed(lambda valid: asked.append(valid), ahead=1, last=T0) as feed:
        assert feed.row("baldy", T0) is None
        assert feed.row("crest", T0) is None
    assert asked == [T0]
