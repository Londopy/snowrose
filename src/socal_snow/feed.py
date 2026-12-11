"""One download of an HRRR hour, shared by every area that asks for it."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

HOUR = timedelta(hours=1)


class Feed:
    """fetch(valid) returns every area's row for an hour, or None. Each hour is fetched once,
    and the hours after the one asked for are started early, up to `ahead` in flight and never
    past `last`. A fetch that fails raises when its hour is asked for."""

    def __init__(self, fetch, ahead, last):
        self.fetch, self.ahead, self.last = fetch, ahead, last
        self.pool = ThreadPoolExecutor(ahead)
        self.hours = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.pool.shutdown(cancel_futures=True)

    def row(self, area, valid):
        for k in range(self.ahead):
            hour = valid + k * HOUR
            if (k == 0 or hour <= self.last) and hour not in self.hours:
                self.hours[hour] = self.pool.submit(self.fetch, hour)
        rows = self.hours[valid].result()
        return rows and rows[area]
