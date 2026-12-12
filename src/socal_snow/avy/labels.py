"""Forecaster danger ratings, one row per center, zone, day and elevation band."""

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

COLUMNS = ("center", "zone", "date", "band", "level", "problems")
BANDS = ("below", "near", "above")
PROBLEMS = (
    "storm_slab",
    "wind_slab",
    "persistent_slab",
    "deep_slab",
    "wet_slab",
    "wet_loose",
    "dry_loose",
    "cornice",
    "glide",
)


class LabelError(ValueError):
    pass


@dataclass(frozen=True)
class Label:
    center: str
    zone: str
    day: date
    band: str
    level: int  # 0 when the center gave no rating, else 1 to 5
    problems: tuple[str, ...]


def read_labels(path: Path) -> list[Label]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise LabelError(f"{path}: no column named {', '.join(missing)}")
        labels = []
        seen = {}
        for row in reader:
            line = reader.line_num
            label = _label(row, line)
            key = (label.center, label.zone, label.day, label.band)
            if key in seen:
                raise LabelError(
                    f"line {seen[key]} and line {line} both rate {label.center} {label.zone} "
                    f"{label.day} {label.band}"
                )
            seen[key] = line
            labels.append(label)
    return labels


def _label(row: dict, line: int) -> Label:
    if None in row:
        raise LabelError(f"line {line}: more fields than the header has")
    if None in row.values():
        raise LabelError(f"line {line}: fewer fields than the header has")
    values = {c: row[c].strip() for c in COLUMNS}
    for column in ("center", "zone"):
        if not values[column]:
            raise LabelError(f"line {line}: {column} is empty")
    band = values["band"]
    if band not in BANDS:
        raise LabelError(f"line {line}: band {band!r} is not one of {', '.join(BANDS)}")
    problems = sorted({p.strip() for p in values["problems"].split(";") if p.strip()})
    for problem in problems:
        if problem not in PROBLEMS:
            raise LabelError(f"line {line}: problem {problem!r} is not a known avalanche problem")
    return Label(
        center=values["center"],
        zone=values["zone"],
        day=_day(values["date"], line),
        band=band,
        level=_level(values["level"], line),
        problems=tuple(problems),
    )


def _day(text: str, line: int) -> date:
    # fromisoformat also takes 20200115 and week dates like 2020-W03-3
    if len(text) == 10 and text[4] == text[7] == "-":
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    raise LabelError(f"line {line}: date {text!r} is not YYYY-MM-DD")


def _level(text: str, line: int) -> int:
    if text in ("0", "1", "2", "3", "4", "5"):
        return int(text)
    raise LabelError(f"line {line}: level {text!r} is not a whole number from 0 to 5")
