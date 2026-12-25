"""Small read-only reader for Excel workbooks (``.xlsx``).

Reads only what a timesheet import needs: the visible worksheets and the
values of their cells. Formulas count with the result Excel stored. Numbers
in a date or time format become ``datetime`` or ``timedelta`` (time of day or
duration). No additional Python package is needed.

The file comes from an upload and is not trusted: sizes are limited and
document type declarations (entity expansion) are refused.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from pathlib import Path
import re
from typing import IO
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
import zlib

type Cell = str | float | bool | datetime | timedelta

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_PART_SIZE = 80 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 60

_OLE_MAGIC = b"\xd0\xcf\x11\xe0"
_WORKBOOK = "xl/workbook.xml"
_EPOCH = datetime(1899, 12, 30)
_EPOCH_1904 = datetime(1904, 1, 1)
# from here on a date-formatted number is a date (1954 or later), below a time
_MIN_DATE_SERIAL = 20_000
_MAX_DATE_SERIAL = 80_000  # 2119

# built-in number formats that show a date or a time
_DATE_FORMATS = frozenset({*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)})
_FORMAT_LITERALS = re.compile(r'"[^"]*"|\\.|_.|\*.|\[(?!h+\]|m+\]|s+\])[^\]]*\]', re.IGNORECASE)
_REFERENCE = re.compile(r"^([A-Z]{1,3})(\d+)$")


class XlsxError(ValueError):
    """The file cannot be read; ``code`` names the reason."""

    def __init__(self, code: str) -> None:
        """Remember the reason."""
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class Sheet:
    """A worksheet: row number (from 1) → column index (from 0) → value."""

    name: str
    rows: dict[int, dict[int, Cell]] = field(default_factory=dict)


def column_letter(index: int) -> str:
    """Excel name of a column index (0 → ``A``, 26 → ``AA``)."""
    name = ""
    number = index + 1
    while number:
        number, rest = divmod(number - 1, 26)
        name = chr(65 + rest) + name
    return name


def _column_index(letters: str) -> int:
    index = 0
    for char in letters:
        index = index * 26 + ord(char) - 64
    return index - 1


def serial_to_datetime(value: float, date1904: bool = False) -> datetime | None:
    """Local date and time of an Excel serial number (whole seconds)."""
    if not _MIN_DATE_SERIAL <= value <= _MAX_DATE_SERIAL:
        return None
    # 46034.3416666667 is 08:12:00 with a tiny rounding error
    seconds = round(value * 86400)
    return (_EPOCH_1904 if date1904 else _EPOCH) + timedelta(seconds=seconds)


def _is_date_format(code: str) -> bool:
    """Whether a number format shows a date or a time."""
    text = _FORMAT_LITERALS.sub("", code.split(";")[0]).lower()
    if "general" in text or "standard" in text:
        return False
    if any(char in text for char in "dyhs"):
        return True
    return "m" in text and not any(char in text for char in "#0")


def _local(tag: str) -> str:
    """Tag name without the namespace (transitional and strict files differ)."""
    return tag.rpartition("}")[2]


def _open(archive: ZipFile, name: str) -> IO[bytes]:
    try:
        info = archive.getinfo(name)
    except KeyError:
        raise XlsxError("not_xlsx") from None
    if info.file_size > MAX_PART_SIZE:
        raise XlsxError("too_large")
    with archive.open(info) as probe:
        if b"<!DOCTYPE" in probe.read(1024).upper():
            raise XlsxError("not_xlsx")
    return archive.open(info)


def _iter(archive: ZipFile, name: str, wanted: frozenset[str]) -> Iterator[ET.Element]:
    """Complete elements with a wanted name, streamed; freed after use."""
    with _open(archive, name) as stream:
        root: ET.Element | None = None
        for event, element in ET.iterparse(stream, events=("start", "end")):
            if root is None:
                root = element
            if event == "end" and _local(element.tag) in wanted:
                yield element
                element.clear()


def _text(element: ET.Element) -> str:
    """Text of a string item: plain or rich text, without phonetic hints."""
    parts: list[str] = []
    for child in element:
        name = _local(child.tag)
        if name == "t":
            parts.append(child.text or "")
        elif name == "r":
            parts.extend(t.text or "" for t in child if _local(t.tag) == "t")
    return "".join(parts)


def _shared_strings(archive: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    return [_text(e) for e in _iter(archive, "xl/sharedStrings.xml", frozenset({"si"}))]


def _date_styles(archive: ZipFile) -> set[int]:
    """Indexes of the cell styles with a date or time format."""
    if "xl/styles.xml" not in archive.namelist():
        return set()
    custom: dict[int, str] = {}
    result: set[int] = set()
    for element in _iter(archive, "xl/styles.xml", frozenset({"numFmt", "cellXfs"})):
        if _local(element.tag) == "numFmt":
            custom[int(element.get("numFmtId", "0"))] = element.get("formatCode", "")
            continue
        for index, style in enumerate(element):
            number = int(style.get("numFmtId", "0"))
            if number in custom:
                if _is_date_format(custom[number]):
                    result.add(index)
            elif number in _DATE_FORMATS:
                result.add(index)
    return result


def _sheet_parts(archive: ZipFile) -> tuple[list[tuple[str, str]], bool]:
    """Visible worksheets as ``(name, part)`` and the 1904 date system flag."""
    targets: dict[str, str] = {}
    relations = "xl/_rels/workbook.xml.rels"
    for element in _iter(archive, relations, frozenset({"Relationship"})):
        if element.get("Type", "").endswith("/worksheet"):
            target = element.get("Target", "")
            part = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            targets[element.get("Id", "")] = part
    sheets: list[tuple[str, str]] = []
    date1904 = False
    for element in _iter(archive, _WORKBOOK, frozenset({"workbookPr", "sheet"})):
        if _local(element.tag) == "workbookPr":
            date1904 = element.get("date1904", "0") in ("1", "true")
            continue
        if element.get("state", "visible") != "visible":
            continue
        relation = next((v for k, v in element.attrib.items() if _local(k) == "id"), "")
        if relation in targets:
            sheets.append((element.get("name", ""), targets[relation]))
    return sheets, date1904


def _value(
    cell: ET.Element, strings: list[str], date_styles: set[int], date1904: bool
) -> Cell | None:
    kind = cell.get("t", "n")
    raw: str | None = None
    for child in cell:
        name = _local(child.tag)
        if name == "v":
            raw = child.text
        elif name == "is":
            return _text(child).strip() or None
    if raw is None or kind == "e":
        return None
    if kind == "s":
        index = int(raw)
        return (strings[index].strip() or None) if index < len(strings) else None
    if kind == "str":
        return raw.strip() or None
    if kind == "b":
        return raw == "1"
    if kind == "d":
        try:
            return datetime.fromisoformat(raw).replace(tzinfo=None)
        except ValueError:
            return raw
    number = float(raw)
    if not math.isfinite(number):
        return None
    if int(cell.get("s", "0")) not in date_styles:
        return number
    moment = serial_to_datetime(number, date1904)
    if moment is not None:
        return moment
    if not 0 <= number < _MIN_DATE_SERIAL:
        return number
    return timedelta(seconds=round(number * 86400))


def _read_sheet(
    archive: ZipFile, name: str, part: str, strings: list[str], styles: set[int], date1904: bool
) -> Sheet:
    sheet = Sheet(name)
    row_number = 0
    for row in _iter(archive, part, frozenset({"row"})):
        row_number = int(row.get("r", row_number + 1))
        values: dict[int, Cell] = {}
        column = -1
        for cell in row:
            match = _REFERENCE.match(cell.get("r", ""))
            column = _column_index(match.group(1)) if match else column + 1
            if column >= MAX_COLUMNS:
                break
            value = _value(cell, strings, styles, date1904)
            if value is not None:
                values[column] = value
        if values:
            sheet.rows[row_number] = values
            if len(sheet.rows) > MAX_ROWS:
                raise XlsxError("too_many_rows")
    return sheet


def read_workbook(path: Path) -> list[Sheet]:
    """All visible worksheets of a workbook (blocking, run in the executor)."""
    if path.stat().st_size > MAX_FILE_SIZE:
        raise XlsxError("too_large")
    with path.open("rb") as stream:
        if stream.read(4) == _OLE_MAGIC:
            raise XlsxError("old_or_protected")  # .xls or protected by a password
    try:
        with ZipFile(path) as archive:
            parts, date1904 = _sheet_parts(archive)
            strings = _shared_strings(archive)
            styles = _date_styles(archive)
            sheets = [
                _read_sheet(archive, name, part, strings, styles, date1904) for name, part in parts
            ]
    except XlsxError:
        raise
    except (
        BadZipFile,
        zlib.error,
        ET.ParseError,
        ValueError,
        OverflowError,
        RuntimeError,
        NotImplementedError,
        OSError,
        EOFError,
    ) as err:
        raise XlsxError("not_xlsx") from err
    if not sheets:
        raise XlsxError("no_sheet")
    return sheets
