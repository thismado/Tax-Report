"""Tests for the reader of Excel workbooks."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from zipfile import ZipFile

import pytest

from custom_components.arbeitszeit_steuer.logic import xlsx
from custom_components.arbeitszeit_steuer.logic.xlsx import (
    XlsxError,
    _is_date_format,
    column_letter,
    read_workbook,
)

from .xlsx_files import write_xlsx


@pytest.mark.parametrize("date1904", [False, True])
def test_values(tmp_path: Path, date1904: bool) -> None:
    """Texts, numbers, dates and times keep their meaning."""
    path = write_xlsx(
        tmp_path / "a.xlsx",
        {
            "Tabelle & Co": [
                ["  Büro ", 30, 8.5],
                [],
                [date(2026, 1, 5), datetime(2026, 1, 5, 8, 12), time(16, 4), None, "x"],
                [timedelta(hours=30, minutes=10)],
            ]
        },
        date1904=date1904,
    )
    (sheet,) = read_workbook(path)
    assert sheet.name == "Tabelle & Co"
    assert sheet.rows == {
        1: {0: "Büro", 1: 30.0, 2: 8.5},
        3: {
            0: datetime(2026, 1, 5),
            1: datetime(2026, 1, 5, 8, 12),
            2: timedelta(hours=16, minutes=4),
            4: "x",
        },
        4: {0: timedelta(hours=30, minutes=10)},
    }


def test_hidden_sheets_are_ignored(tmp_path: Path) -> None:
    """Lookup lists on hidden sheets are not offered."""
    path = write_xlsx(
        tmp_path / "a.xlsx", {"Listen": [["x"]], "Zeiten": [["y"]]}, hidden=("Listen",)
    )
    assert [s.name for s in read_workbook(path)] == ["Zeiten"]
    path = write_xlsx(tmp_path / "b.xlsx", {"Listen": [["x"]]}, hidden=("Listen",))
    with pytest.raises(XlsxError, match="no_sheet"):
        read_workbook(path)


def test_inline_rich_and_error_cells(tmp_path: Path) -> None:
    """Rich text is joined; error values and formulas without a result are empty."""
    path = write_xlsx(tmp_path / "a.xlsx", {"T": [["x"]]})
    with ZipFile(path) as old:
        parts = {name: old.read(name) for name in old.namelist()}
    parts["xl/worksheets/sheet1.xml"] = (
        b'<worksheet xmlns="http://purl.oclc.org/ooxml/spreadsheetml/main"><sheetData><row>'
        b'<c t="inlineStr"><is><r><t>Dienst</t></r><r><t>reise</t></r></is></c>'
        b'<c t="e"><v>#REF!</v></c><c><f>1+1</f></c><c t="str"><f>A1</f><v>ok</v></c>'
        b'<c t="b"><v>1</v></c><c t="d"><v>2026-01-05T08:00:00</v></c><c><v>NaN</v></c>'
        b"</row></sheetData></worksheet>"
    )
    with ZipFile(path, "w") as new:
        for name, data in parts.items():
            new.writestr(name, data)
    (sheet,) = read_workbook(path)
    assert sheet.rows == {1: {0: "Dienstreise", 3: "ok", 4: True, 5: datetime(2026, 1, 5, 8, 0)}}


def test_unreadable_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every unreadable file gives a reason instead of a crash."""
    path = tmp_path / "a.xlsx"

    def _code() -> str:
        with pytest.raises(XlsxError) as err:
            read_workbook(path)
        return err.value.code

    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 512)
    assert _code() == "old_or_protected"
    path.write_text("Datum;Start;Ende")
    assert _code() == "not_xlsx"
    with ZipFile(path, "w") as archive:
        archive.writestr("content.xml", "<x/>")
    assert _code() == "not_xlsx"

    write_xlsx(path, {"T": [["x"]]})
    with ZipFile(path) as old:
        parts = {name: old.read(name) for name in old.namelist()}
    bomb = b'<!DOCTYPE a [<!ENTITY b "bb">]>' + parts["xl/sharedStrings.xml"]
    with ZipFile(path, "w") as new:
        for name, data in parts.items():
            new.writestr(name, bomb if name == "xl/sharedStrings.xml" else data)
    assert _code() == "not_xlsx"

    write_xlsx(path, {"T": [["x"], ["y"], ["z"]]})
    path.write_bytes(path.read_bytes()[:400])
    assert _code() == "not_xlsx"
    write_xlsx(path, {"T": [["x"], ["y"], ["z"]]})
    monkeypatch.setattr(xlsx, "MAX_ROWS", 2)
    assert _code() == "too_many_rows"
    monkeypatch.setattr(xlsx, "MAX_PART_SIZE", 10)
    assert _code() == "too_large"
    monkeypatch.setattr(xlsx, "MAX_FILE_SIZE", 10)
    assert _code() == "too_large"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("dd\\.mm\\.yyyy\\,\\ hh:mm", True),
        ('[h]"h" m"m"', True),
        ("[$-407]d. mmmm yyyy", True),
        ("mm:ss.0", True),
        ("General", False),
        ("0.00", False),
        ('0.0" Std."', False),
        ("#,##0.00 [$€-407];[Red]-#,##0.00", False),
        ("@", False),
    ],
)
def test_date_formats(code: str, expected: bool) -> None:
    """Only formats that show a date or a time count."""
    assert _is_date_format(code) is expected


def test_column_letter() -> None:
    """Names as shown in Excel."""
    assert [column_letter(i) for i in (0, 25, 26, 51, 52)] == ["A", "Z", "AA", "AZ", "BA"]
