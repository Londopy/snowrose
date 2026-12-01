"""UTC hours as text, the way every file here writes them."""
from datetime import datetime, timezone

FORMAT = "%Y-%m-%dT%H:%MZ"


def parse_time(text):
    return datetime.strptime(text, FORMAT).replace(tzinfo=timezone.utc)


def format_time(t):
    return t.astimezone(timezone.utc).strftime(FORMAT)
