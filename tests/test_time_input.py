"""Tests for parsing typed times."""

from __future__ import annotations

from datetime import time

import pytest

from custom_components.arbeitszeit_steuer.logic.time_input import (
    format_hhmm,
    format_hours_de,
    parse_break_input,
    parse_time_input,
    parse_time_range,
    parse_time_ranges,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("8:05", time(8, 5)),
        ("08:05", time(8, 5)),
        ("8.05", time(8, 5)),
        ("8,05", time(8, 5)),
        ("8 05", time(8, 5)),
        ("805", time(8, 5)),
        ("0805", time(8, 5)),
        ("1745", time(17, 45)),
        ("8", time(8, 0)),
        ("08", time(8, 0)),
        ("17 Uhr", time(17, 0)),
        ("17:30 uhr", time(17, 30)),
        ("7h", time(7, 0)),
        ("  9:15  ", time(9, 15)),
        ("0:00", time(0, 0)),
        ("23:59", time(23, 59)),
    ],
)
def test_parse_time_valid(text: str, expected: time) -> None:
    """Valid inputs are parsed."""
    assert parse_time_input(text) == expected


@pytest.mark.parametrize(
    "text",
    [None, "", "   ", "24:00", "8:60", "12345", "abc", "8:5", "-1", "8:05:00", "8::05", "2460"],
)
def test_parse_time_invalid(text: str | None) -> None:
    """Invalid inputs return None."""
    assert parse_time_input(text) is None


def test_parse_time_range() -> None:
    """Ranges with different separators."""
    assert parse_time_range("8:00-12:00") == (time(8), time(12))
    assert parse_time_range("8 - 12") == (time(8), time(12))
    assert parse_time_range("08:00 bis 12:30") == (time(8), time(12, 30))
    assert parse_time_range("8:00–12:00") == (time(8), time(12))
    assert parse_time_range("12:00-8:00") is None
    assert parse_time_range("8:00-8:00") is None
    assert parse_time_range("8:00") is None


def test_parse_time_ranges() -> None:
    """Lists of ranges are sorted and must not overlap."""
    assert parse_time_ranges("12:30-16:45, 8:00-12:00") == [
        (time(8), time(12)),
        (time(12, 30), time(16, 45)),
    ]
    assert parse_time_ranges("8-12; 13-17") == [(time(8), time(12)), (time(13), time(17))]
    assert parse_time_ranges("8-12, 11-15") is None
    assert parse_time_ranges("8-12, quatsch") is None
    assert parse_time_ranges("") is None
    assert parse_time_ranges(None) is None


def test_parse_break_input() -> None:
    """Breaks are ranges or minutes."""
    assert parse_break_input("30") == 30
    assert parse_break_input("45 min") == 45
    assert parse_break_input("20 Minuten") == 20
    assert parse_break_input("12:00-12:30") == (time(12), time(12, 30))
    assert parse_break_input("0") is None
    assert parse_break_input("601") is None
    assert parse_break_input("") is None
    assert parse_break_input("lang") is None


def test_format() -> None:
    """Formatting helpers."""
    assert format_hhmm(0) == "0:00"
    assert format_hhmm(485) == "8:05"
    assert format_hhmm(-90) == "-1:30"
    assert format_hours_de(468) == "7,8 h"
    assert format_hours_de(480, 2) == "8,00 h"
