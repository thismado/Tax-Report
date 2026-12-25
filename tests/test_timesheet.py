"""Tests for the recognition of timesheets."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pytest

from custom_components.arbeitszeit_steuer.logic.timesheet import (
    IssueCode,
    Layout,
    Role,
    count_labels,
    detect_layout,
    normalize,
    parse_break,
    parse_clock,
    parse_date,
    read_timesheet,
)

from .xlsx_files import stamp_list


def _rows(table: list[list[Any]]) -> dict[int, dict[int, Any]]:
    """The form of a read worksheet."""
    return {
        n: values
        for n, row in enumerate(table, start=1)
        if (values := {i: v.strip() if isinstance(v, str) else v for i, v in enumerate(row) if v})
    }


def _t(hour: int, minute: int = 0) -> timedelta:
    return timedelta(hours=hour, minutes=minute)


def _read(table: list[list[Any]], **learned: Any):
    rows = _rows(table)
    layout = detect_layout(rows, learned.get("learned"))
    return layout, read_timesheet(rows, layout)


def _times(sheet) -> list[str]:
    return [f"{s.start:%d. %H:%M}-{s.end:%H:%M}" for s in sheet.slots]


def test_stamp_list() -> None:
    """One row per stamp: starts and ends become sessions, a gap is reported."""
    layout, sheet = _read(stamp_list())
    assert layout.header_row == 2
    assert layout.columns == {Role.KIND: 0, Role.DATE: 1, Role.LOCATION: 2}
    assert layout.events and not layout.missing()
    assert _times(sheet) == [
        "12. 08:12-16:48",
        "13. 06:30-17:40",
        "14. 09:05-11:50",
        "14. 13:20-17:10",
        "15. 13:02-18:33",
    ]
    assert [(s.row, s.end_row) for s in sheet.slots][:2] == [(3, 4), (5, 6)]
    (issue,) = sheet.issues
    assert (issue.code, issue.row, issue.day, issue.text) == (
        IssueCode.MISSING_END,
        11,
        date(2026, 1, 15),
        "08:41",
    )
    assert count_labels(sheet.slots) == [("Homeoffice", 3), ("Auswärts", 1), ("Büro", 1)]


def test_stamp_list_newest_first_with_time_column() -> None:
    """The order of the rows does not matter; date and time may be separate."""
    table = [
        ["Tag", "Uhrzeit", "Buchung", "Bemerkung"],
        ["06.01.2026", "01:30", "Gehen", None],
        ["05.01.2026", "18:00", "Kommen", "Spätschicht"],
        ["05.01.2026", "12:00", "Gehen", None],
        ["05.01.2026", "08:00", "Kommen", None],
        ["04.01.2026", "17:00", "Gehen", None],
        ["04.01.2026", "18:00", "Storno", None],
        ["irgendwann", "18:00", "Gehen", None],
        ["04.01.2026", "25:00", "Gehen", None],
        [None, "Summe", None, None],
    ]
    layout, sheet = _read(table)
    assert layout.columns == {Role.KIND: 2, Role.DATE: 0, Role.TIME: 1, Role.NOTE: 3}
    assert _times(sheet) == ["05. 08:00-12:00", "05. 18:00-01:30"]
    assert sheet.slots[1].note == "Spätschicht"
    assert [(i.row, i.code) for i in sheet.issues] == [
        (6, IssueCode.MISSING_START),
        (7, IssueCode.UNKNOWN_KIND),
        (8, IssueCode.NO_DATE),
        (9, IssueCode.BAD_TIME),
        (10, IssueCode.UNKNOWN_KIND),
    ]


def test_forgotten_stamps_do_not_join_days() -> None:
    """A start without an end is not paired with the end of the next day."""
    table = [
        ["Art", "Zeitpunkt"],
        ["Start", datetime(2026, 1, 5, 8, 0)],
        ["Ende", datetime(2026, 1, 6, 17, 0)],
        ["Start", datetime(2026, 1, 7, 8, 0)],
    ]
    _, sheet = _read(table)
    assert not sheet.slots
    assert [(i.row, i.code) for i in sheet.issues] == [
        (2, IssueCode.MISSING_END),
        (3, IssueCode.MISSING_START),
        (4, IssueCode.MISSING_END),
    ]


def test_session_rows() -> None:
    """One row per session, with break, location and note."""
    day = datetime(2026, 1, 5)
    table = [
        ["Arbeitszeit Januar"],
        [],
        ["Datum", "Beginn", "Ende", "Pause (min)", "Arbeitsort", "Bemerkung", "Stunden"],
        [day, _t(8), _t(16, 30), 30.0, "Büro", "Teamtag", 8.0],
        [None, _t(18), _t(19), None, "Homeoffice", None, 1.0],  # same day
        [day + timedelta(days=1), "7:58 Uhr", "16.24", "0:45", "Büro", None, 7.7],
        [day + timedelta(days=2), None, None, None, "Urlaub", None, None],
        ["Datum", "Beginn", "Ende", "Pause (min)", "Arbeitsort", "Bemerkung", "Stunden"],
        [day + timedelta(days=3), _t(22), _t(1), None, "Homeoffice", None, 3.0],
        [day + timedelta(days=4), _t(8), None, None, "Büro", None, None],
        [day + timedelta(days=5), "krank", _t(9), None, "Büro", None, None],
        [day + timedelta(days=6), _t(8), _t(8), None, "Büro", None, None],
        [day + timedelta(days=7), _t(8), _t(9), "viel", "Büro", None, None],
        [day + timedelta(days=8), _t(17), _t(16), None, "Büro", None, None],
        ["Summe", None, None, None, None, None, 19.7],
        ["Mustermann", _t(8), _t(9), None, None, None, None],
    ]
    layout, sheet = _read(table)
    assert layout.header_row == 3
    assert layout.columns == {
        Role.DATE: 0,
        Role.START: 1,
        Role.END: 2,
        Role.BREAK: 3,
        Role.LOCATION: 4,
        Role.NOTE: 5,
    }
    assert _times(sheet) == [
        "05. 08:00-16:30",
        "05. 18:00-19:00",
        "06. 07:58-16:24",
        "08. 22:00-01:00",
    ]
    assert [s.break_minutes for s in sheet.slots] == [30, 0, 45, 0]
    assert sheet.slots[0].note == "Teamtag"
    assert sheet.without_times == 1
    assert [(i.row, i.code) for i in sheet.issues] == [
        (10, IssueCode.MISSING_END),
        (11, IssueCode.BAD_TIME),
        (12, IssueCode.EMPTY),
        (13, IssueCode.BAD_BREAK),
        (14, IssueCode.TOO_LONG),
        (16, IssueCode.NO_DATE),
    ]


def test_date_and_time_in_begin_and_end() -> None:
    """Begin and end may contain the date; no date column is needed."""
    table = [
        ["Start time", "End time", "Location"],
        [datetime(2026, 1, 5, 8, 0), datetime(2026, 1, 5, 12, 0), "Office"],
        [datetime(2026, 1, 5, 8, 0), datetime(2026, 1, 5, 12, 0), "office"],
        [datetime(2026, 1, 5, 11, 0), datetime(2026, 1, 5, 13, 0), "Office"],
        [datetime(2026, 1, 6, 8, 0), datetime(2026, 1, 8, 12, 0), "Office"],
    ]
    layout, sheet = _read(table)
    assert Role.DATE not in layout.columns and not layout.missing()
    assert _times(sheet) == ["05. 08:00-12:00"]
    assert sheet.repeated == 1
    assert [(i.row, i.code) for i in sheet.issues] == [
        (4, IssueCode.OVERLAP),
        (5, IssueCode.TOO_LONG),
    ]


def test_unknown_headers_are_assigned_once() -> None:
    """Without known names the user assigns the columns; the names are remembered."""
    table = [
        ["Wann", "Los", "Fertig", "Wo"],
        [datetime(2026, 1, 5), _t(8), _t(12), "Büro"],
    ]
    layout, sheet = _read(table)
    assert layout.header_row == 1
    assert layout.columns == {Role.DATE: 0}  # found by its content
    assert layout.missing() == [Role.START, Role.END]
    assert not sheet.slots

    learned = {"los": Role.START, "fertig": Role.END, "wo": Role.LOCATION, "wann": Role.DATE}
    layout, sheet = _read(table, learned=learned)
    assert _times(sheet) == ["05. 08:00-12:00"]
    # an excluded column is not found again by its content
    layout, _ = _read(table, learned={"wann": None})
    assert Role.DATE not in layout.columns


def test_table_without_header() -> None:
    """Data from the first row on; columns are called by their letter."""
    table = [[datetime(2026, 1, 5), _t(8), _t(12)]]
    layout, _ = _read(table)
    assert layout == Layout(None, {Role.DATE: 0})
    learned = {"spalte b": Role.START, "spalte c": Role.END}
    _, sheet = _read(table, learned=learned)
    assert _times(sheet) == ["05. 08:00-12:00"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2026, 1, 5, 8, 0), date(2026, 1, 5)),
        (46027.0, date(2026, 1, 5)),
        ("Mo, 5.1.26", date(2026, 1, 5)),
        ("2026-01-05T08:00", date(2026, 1, 5)),
        ("31.02.2026", None),
        ("Summe", None),
        (12.0, None),
        (True, None),
        (None, None),
    ],
)
def test_parse_date(value: Any, expected: date | None) -> None:
    """Dates as cells, serial numbers and text."""
    assert parse_date(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2026, 1, 5, 8, 12), _t(8, 12)),
        (_t(8, 12), _t(8, 12)),
        (_t(24), _t(24)),
        (_t(30), None),
        (0.5, _t(12)),
        (8.0, _t(8)),
        (1630.0, _t(16, 30)),
        (8.5, None),  # 8:30 or 8:50?
        (46027.75, _t(18)),
        ("05.01.2026, 08:12", _t(8, 12)),
        ("08:12:12", _t(8, 12)),
        ("24:00", _t(24)),
        ("morgens", None),
        (True, None),
        (None, None),
    ],
)
def test_parse_clock(value: Any, expected: timedelta | None) -> None:
    """Times as cells, numbers and text; ambiguous numbers stay unread."""
    assert parse_clock(value) == expected


@pytest.mark.parametrize(
    ("value", "header", "expected"),
    [
        (None, "Pause", 0),
        (_t(0, 45), "Pause", 45),
        (30.0, "Pause", 30),
        (0.5, "Pause", 30),
        (1.0, "Pause", 60),
        (1.0, "Pause (min)", 1),
        (0.75, "Pause in h", 45),
        ("0:30", "Pause", 30),
        ("00:30:00", "Pause", 30),
        ("30 min", "Pause", 30),
        ("30 Min.", "Pause", 30),
        ("0,5 Std.", "Pause", 30),
        ("keine", "Pause", 0),
        ("30 km", "Pause", None),
        ("lang", "Pause", None),
        (True, "Pause", None),
    ],
)
def test_parse_break(value: Any, header: str, expected: int | None) -> None:
    """Breaks in minutes, hours or as a time."""
    assert parse_break(value, header) == expected


def test_normalize() -> None:
    """Case, punctuation and spaces do not matter."""
    assert normalize(" Kommen / Gehen: ") == "kommen gehen"
    assert normalize("Außendienst") == normalize("AUSSENDIENST")
