"""Parsing of times typed into notifications (e.g. ``8:05``, ``0805``, ``08.05``)."""

from __future__ import annotations

from datetime import time
import itertools
import re

_CLEAN_RE = re.compile(r"\s*(uhr|h)\s*$", re.IGNORECASE)
_SEPARATED_RE = re.compile(r"^(\d{1,2})\s*[:.,\s]\s*(\d{2})$")
_DIGITS_RE = re.compile(r"^\d{1,4}$")
_RANGE_SPLIT_RE = re.compile(r"\s*(?:-|–|—|bis)\s*", re.IGNORECASE)
_LIST_SPLIT_RE = re.compile(r"[,;\n]+")
_MINUTES_RE = re.compile(r"^(\d{1,3})\s*(?:min|minuten|m)?$", re.IGNORECASE)


def parse_time_input(text: str | None) -> time | None:
    """Parse a time of day typed by the user.

    Accepted: ``8:05``, ``08:05``, ``8.05``, ``8,05``, ``8 05``, ``805``,
    ``0805``, ``8``, ``08``, optionally followed by ``Uhr``/``h``.
    Returns ``None`` for invalid input.
    """
    if text is None:
        return None
    value = _CLEAN_RE.sub("", text.strip())
    if not value:
        return None

    hour: int
    minute: int
    if match := _SEPARATED_RE.match(value):
        hour, minute = int(match.group(1)), int(match.group(2))
    elif _DIGITS_RE.match(value):
        if len(value) <= 2:
            hour, minute = int(value), 0
        else:
            hour, minute = int(value[:-2]), int(value[-2:])
    else:
        return None

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return time(hour, minute)


def parse_time_range(text: str) -> tuple[time, time] | None:
    """Parse ``8:00-12:00`` (also ``8-12``, ``08:00 bis 12:00``)."""
    parts = _RANGE_SPLIT_RE.split(text.strip())
    if len(parts) != 2:
        return None
    start, end = parse_time_input(parts[0]), parse_time_input(parts[1])
    if start is None or end is None or end <= start:
        return None
    return start, end


def parse_time_ranges(text: str | None) -> list[tuple[time, time]] | None:
    """Parse a list of ranges like ``8:00-12:00, 12:30-16:45``.

    Ranges must not overlap; they are returned sorted. ``None`` on any error.
    """
    if not text or not text.strip():
        return None
    ranges: list[tuple[time, time]] = []
    for chunk in _LIST_SPLIT_RE.split(text):
        if not chunk.strip():
            continue
        parsed = parse_time_range(chunk)
        if parsed is None:
            return None
        ranges.append(parsed)
    if not ranges:
        return None
    ranges.sort()
    for (_, prev_end), (next_start, _) in itertools.pairwise(ranges):
        if next_start < prev_end:
            return None
    return ranges


def parse_break_input(text: str | None) -> tuple[time, time] | int | None:
    """Parse a break: either a range (``12:00-12:30``) or minutes (``30``, ``30 min``)."""
    if not text or not text.strip():
        return None
    value = text.strip()
    if rng := parse_time_range(value):
        return rng
    if match := _MINUTES_RE.match(value):
        minutes = int(match.group(1))
        if 1 <= minutes <= 600:
            return minutes
    return None


def format_hhmm(minutes: int) -> str:
    """Format minutes as ``H:MM`` (negative values get a minus sign)."""
    sign = "-" if minutes < 0 else ""
    minutes = abs(int(minutes))
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def format_hours_de(minutes: int, digits: int = 1) -> str:
    """Format minutes as German decimal hours, e.g. ``7,8 h``."""
    return f"{minutes / 60:.{digits}f}".replace(".", ",") + " h"
