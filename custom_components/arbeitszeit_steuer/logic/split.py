"""Splitting of sessions at local midnight and minute arithmetic."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, tzinfo


def floor_minute(value: datetime) -> datetime:
    """Drop seconds and microseconds (all stored times are minute precise)."""
    return value.replace(second=0, microsecond=0)


def minutes_between(start: datetime, end: datetime) -> int:
    """Whole minutes between two aware datetimes (correct across DST changes).

    Both values are converted to UTC first: Python subtracts datetimes that
    share a tzinfo object by wall clock, which is wrong on DST change days.
    """
    delta = end.astimezone(UTC) - start.astimezone(UTC)
    return max(0, int(delta.total_seconds() // 60))


def local_midnight(day: date, tz: tzinfo) -> datetime:
    """Start of ``day`` in time zone ``tz``."""
    return datetime.combine(day, time.min, tzinfo=tz)


def split_at_midnight(
    start: datetime, end: datetime, tz: tzinfo
) -> list[tuple[date, datetime, datetime]]:
    """Split ``start``..``end`` into per-day parts at local midnight.

    Returns ``[(date, part_start, part_end), ...]`` in local time. Empty parts
    (zero length) are dropped, except when the whole range is empty.
    """
    start_local = start.astimezone(tz)
    end_local = end.astimezone(tz)
    if end_local <= start_local:
        return [(start_local.date(), start_local, start_local)]

    parts: list[tuple[date, datetime, datetime]] = []
    cursor = start_local
    while cursor < end_local:
        next_midnight = local_midnight(cursor.date() + timedelta(days=1), tz)
        part_end = min(next_midnight, end_local)
        if part_end > cursor:
            parts.append((cursor.date(), cursor, part_end))
        cursor = part_end
    return parts


def combine_local(day: date, value: time, tz: tzinfo) -> datetime:
    """Combine a date and a wall clock time in ``tz``."""
    return datetime.combine(day, value, tzinfo=tz)
