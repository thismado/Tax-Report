"""Tests for the midnight split and minute arithmetic."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from custom_components.arbeitszeit_steuer.logic.split import (
    minutes_between,
    split_at_midnight,
)

TZ = ZoneInfo("Europe/Berlin")


def test_no_split_within_day() -> None:
    """A session within one day stays one part."""
    parts = split_at_midnight(
        datetime(2026, 3, 2, 8, 0, tzinfo=TZ), datetime(2026, 3, 2, 17, 0, tzinfo=TZ), TZ
    )
    assert parts == [
        (
            date(2026, 3, 2),
            datetime(2026, 3, 2, 8, 0, tzinfo=TZ),
            datetime(2026, 3, 2, 17, 0, tzinfo=TZ),
        )
    ]


def test_split_over_midnight() -> None:
    """22:00-02:30 is split into two days."""
    parts = split_at_midnight(
        datetime(2026, 3, 2, 22, 0, tzinfo=TZ), datetime(2026, 3, 3, 2, 30, tzinfo=TZ), TZ
    )
    assert [(d, minutes_between(s, e)) for d, s, e in parts] == [
        (date(2026, 3, 2), 120),
        (date(2026, 3, 3), 150),
    ]
    assert parts[0][2] == parts[1][1] == datetime(2026, 3, 3, 0, 0, tzinfo=TZ)


def test_split_multiple_days() -> None:
    """A session over two midnights yields three parts."""
    parts = split_at_midnight(
        datetime(2026, 3, 2, 23, 0, tzinfo=TZ), datetime(2026, 3, 4, 1, 0, tzinfo=TZ), TZ
    )
    assert [(d, minutes_between(s, e)) for d, s, e in parts] == [
        (date(2026, 3, 2), 60),
        (date(2026, 3, 3), 1440),
        (date(2026, 3, 4), 60),
    ]


def test_split_with_utc_input() -> None:
    """Input in UTC is split at local midnight."""
    utc = ZoneInfo("UTC")
    # 22:30 UTC = 23:30 local (winter time)
    parts = split_at_midnight(
        datetime(2026, 1, 5, 22, 30, tzinfo=utc), datetime(2026, 1, 5, 23, 30, tzinfo=utc), TZ
    )
    assert [(d, minutes_between(s, e)) for d, s, e in parts] == [
        (date(2026, 1, 5), 30),
        (date(2026, 1, 6), 30),
    ]


def test_empty_range() -> None:
    """An empty range returns one zero length part."""
    start = datetime(2026, 3, 2, 8, 0, tzinfo=TZ)
    assert split_at_midnight(start, start, TZ) == [(date(2026, 3, 2), start, start)]


def test_minutes_across_dst_change() -> None:
    """Spring forward: 01:00-04:00 local time are only two real hours."""
    assert (
        minutes_between(
            datetime(2026, 3, 29, 1, 0, tzinfo=TZ), datetime(2026, 3, 29, 4, 0, tzinfo=TZ)
        )
        == 120
    )
    # Fall back: 01:00-04:00 local are four real hours
    assert (
        minutes_between(
            datetime(2026, 10, 25, 1, 0, tzinfo=TZ), datetime(2026, 10, 25, 4, 0, tzinfo=TZ)
        )
        == 240
    )
    # A whole spring forward day has 23 hours
    parts = split_at_midnight(
        datetime(2026, 3, 28, 12, 0, tzinfo=TZ), datetime(2026, 3, 30, 0, 0, tzinfo=TZ), TZ
    )
    assert [(d, minutes_between(s, e)) for d, s, e in parts] == [
        (date(2026, 3, 28), 720),
        (date(2026, 3, 29), 23 * 60),
    ]
