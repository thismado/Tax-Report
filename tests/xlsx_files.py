"""Writes small Excel workbooks for the tests (invented data only)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

_MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_STYLES = (
    f'<styleSheet {_MAIN}><numFmts count="2">'
    '<numFmt numFmtId="164" formatCode="dd\\.mm\\.yyyy\\,\\ hh:mm"/>'
    '<numFmt numFmtId="165" formatCode="[h]&quot;h&quot;\\ m&quot;m&quot;"/></numFmts>'
    '<cellStyleXfs count="1"><xf numFmtId="0"/></cellStyleXfs><cellXfs count="5">'
    '<xf numFmtId="0"/><xf numFmtId="164"/><xf numFmtId="14"/><xf numFmtId="20"/>'
    '<xf numFmtId="165"/></cellXfs></styleSheet>'
)

type Value = str | int | float | datetime | date | time | timedelta | None


def _cell(reference: str, value: Value, strings: list[str], epoch: datetime) -> str:
    style = 0
    if isinstance(value, str):
        strings.append(value)
        return f'<c r="{reference}" t="s"><v>{len(strings) - 1}</v></c>'
    if isinstance(value, datetime):
        style, value = 1, (value - epoch) / timedelta(days=1)
    elif isinstance(value, date):
        style, value = 2, (datetime.combine(value, time.min) - epoch).days
    elif isinstance(value, time):
        style, value = 3, (value.hour * 60 + value.minute) / 1440
    elif isinstance(value, timedelta):
        style, value = 4, value / timedelta(days=1)
    return f'<c r="{reference}" s="{style}"><v>{value}</v></c>'


def write_xlsx(
    path: Path,
    sheets: dict[str, list[list[Value]]],
    *,
    date1904: bool = False,
    hidden: tuple[str, ...] = (),
) -> Path:
    """Write a workbook; ``None`` leaves a cell empty."""
    epoch = datetime(1904, 1, 1) if date1904 else datetime(1899, 12, 30)
    strings: list[str] = []
    names, relations = "", ""
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for number, (name, rows) in enumerate(sheets.items(), start=1):
            body = ""
            for row_number, row in enumerate(rows, start=1):
                cells = "".join(
                    _cell(f"{chr(65 + i)}{row_number}", v, strings, epoch)
                    for i, v in enumerate(row)
                    if v is not None
                )
                body += f'<row r="{row_number}">{cells}</row>'
            archive.writestr(
                f"xl/worksheets/sheet{number}.xml",
                f"<worksheet {_MAIN}><sheetData>{body}</sheetData></worksheet>",
            )
            state = ' state="hidden"' if name in hidden else ""
            names += f'<sheet name="{escape(name)}" sheetId="{number}"{state} r:id="r{number}"/>'
            relations += (
                f'<Relationship Id="r{number}" Type="{_REL}/worksheet" '
                f'Target="worksheets/sheet{number}.xml"/>'
            )
        items = "".join(f"<si><t xml:space='preserve'>{escape(s)}</t></si>" for s in strings)
        archive.writestr("xl/sharedStrings.xml", f"<sst {_MAIN}>{items}</sst>")
        archive.writestr("xl/styles.xml", _STYLES)
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook {_MAIN} xmlns:r="{_REL}"><workbookPr date1904="{int(date1904)}"/>'
            f"<sheets>{names}</sheets></workbook>",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{_PACKAGE_REL}">{relations}</Relationships>',
        )
    return path


def stamp_list() -> list[list[Value]]:
    """A list with one row per stamp, like many time clock tables."""
    return [
        ["Stempelliste"],
        ["Kommend/Gehend", "Datum und Zeit", "Ort", "Soll", "Ist"],
        ["Start", datetime(2026, 1, 12, 8, 12), "Homeoffice", datetime(2026, 1, 12, 16, 42)],
        ["Ende", datetime(2026, 1, 12, 16, 48), "Homeoffice", None, timedelta(hours=8, minutes=6)],
        ["Start", datetime(2026, 1, 13, 6, 30), "Auswärts ", datetime(2026, 1, 13, 15, 0)],
        ["Ende", datetime(2026, 1, 13, 17, 40), "Auswärts", None, timedelta(hours=10, minutes=40)],
        ["Start", datetime(2026, 1, 14, 9, 5), "Büro", datetime(2026, 1, 14, 17, 35)],
        ["Ende", datetime(2026, 1, 14, 11, 50), "Büro", None, timedelta(hours=2, minutes=15)],
        ["Start", datetime(2026, 1, 14, 13, 20), "Homeoffice", datetime(2026, 1, 14, 21, 50)],
        ["Ende", datetime(2026, 1, 14, 17, 10), "Homeoffice", None, timedelta(hours=3, minutes=20)],
        ["Start", datetime(2026, 1, 15, 8, 41), "Homeoffice", datetime(2026, 1, 15, 17, 11)],
        ["Start", datetime(2026, 1, 15, 13, 2), "Homeoffice", datetime(2026, 1, 15, 21, 32)],
        ["Ende", datetime(2026, 1, 15, 18, 33), "Homeoffice", None, timedelta(hours=5, minutes=1)],
    ]
