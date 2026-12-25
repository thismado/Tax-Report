"""Import of working times from Excel files, with preview and undo.

The file is uploaded from the correction card. Nothing is written before the
user has seen the preview: per day, the times of the file are compared with
the existing ones. Existing times stay unless the user replaces a day. Every
import is remembered and can be taken back as a whole.

Uploaded tables are kept in memory only (the last few), so columns and
locations can be assigned without uploading the file again.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, Location, Source
from .logic.split import split_at_midnight
from .logic.timesheet import (
    Issue,
    Layout,
    Role,
    Rows,
    Slot,
    count_labels,
    detect_layout,
    example,
    header_text,
    normalize,
    read_timesheet,
    used_columns,
)
from .logic.xlsx import Cell, Sheet, XlsxError, column_letter, read_workbook
from .models import BreakEntry, JournalEntry, SessionEntry, VoidEntry, new_id

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitCoordinator

MAX_UPLOADS: Final = 3
MAX_HISTORY: Final = 20
SKIP: Final = "skip"  # location "do not import"

_LOCATION_WORDS: dict[Location, tuple[str, ...]] = {
    Location.HOMEOFFICE: (
        "homeoffice",
        "home office",
        "home",
        "ho",
        "zuhause",
        "zu hause",
        "heimarbeit",
        "telearbeit",
        "mobiles arbeiten",
        "mobile arbeit",
        "remote",
    ),
    Location.OFFICE: ("büro", "buero", "im büro", "office", "firma", "betrieb"),
    Location.BUSINESS_TRIP: (
        "dienstreise",
        "geschäftsreise",
        "reise",
        "business trip",
        "business_trip",
        "auswärts",
        "auswärtstätigkeit",
        "außendienst",
        "kunde",
        "beim kunden",
        "kundentermin",
        "vor ort",
        "unterwegs",
    ),
}
LOCATION_BY_LABEL = {normalize(w): loc for loc, words in _LOCATION_WORDS.items() for w in words}


class ExcelImportError(Exception):
    """The request cannot be fulfilled; ``code`` is translated by the card."""

    def __init__(self, code: str) -> None:
        """Remember the reason."""
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class Upload:
    """An uploaded workbook."""

    id: str
    name: str
    sheets: list[Sheet]


_UPLOADS: HassKey[OrderedDict[str, Upload]] = HassKey(f"{DOMAIN}_uploads")


@dataclass(slots=True)
class Request:
    """What the user chose in the card; ``None``: recognised automatically."""

    sheet: int | None = None
    header_row: int | None = None
    columns: Mapping[int, Role | None] | None = None
    locations: Mapping[str, str | None] = field(default_factory=dict)


@dataclass(slots=True)
class Part:
    """The part of a session on one calendar day."""

    day: date
    start: datetime
    end: datetime
    location: Location
    slot: Slot
    first: bool

    @property
    def key(self) -> tuple[datetime, datetime, Location]:
        """Two sessions with the same key are the same session."""
        return (self.start, self.end, self.location)


def _key(session: SessionEntry) -> tuple[datetime, datetime, Location]:
    return (session.start, session.end, session.location)


@dataclass(slots=True)
class DayPlan:
    """What an import does with a day."""

    day: date
    parts: list[Part]
    existing: list[SessionEntry]
    status: str  # new | existing | conflict | running

    def new_parts(self) -> list[Part]:
        """Sessions of the file that do not exist yet."""
        known = {_key(s) for s in self.existing}
        return [p for p in self.parts if p.key not in known]


@dataclass(slots=True)
class Plan:
    """Result of comparing a table with the journal."""

    sheet_index: int
    rows: Rows
    layout: Layout
    automatic: Layout  # without the user's choice in this dialog
    days: list[DayPlan]
    issues: list[Issue]
    labels: list[tuple[str, int, str | None]]  # label, sessions, location
    future: int = 0
    skipped: int = 0
    unassigned: int = 0
    without_times: int = 0
    repeated: int = 0


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------
async def async_open_upload(hass: HomeAssistant, file_id: str, name: str) -> Upload:
    """Read an uploaded file; it is deleted afterwards."""

    def _read() -> list[Sheet]:
        with process_uploaded_file(hass, file_id) as path:
            return read_workbook(Path(path))

    try:
        sheets = await hass.async_add_executor_job(_read)
    except XlsxError as err:
        raise ExcelImportError(err.code) from err
    except ValueError as err:
        raise ExcelImportError("upload_expired") from err
    upload = Upload(new_id(), name, sheets)
    uploads = hass.data.setdefault(_UPLOADS, OrderedDict())
    uploads[upload.id] = upload
    while len(uploads) > MAX_UPLOADS:
        uploads.popitem(last=False)
    return upload


def get_upload(hass: HomeAssistant, upload_id: str) -> Upload:
    """An uploaded workbook that is still in memory."""
    upload = hass.data.get(_UPLOADS, {}).get(upload_id)
    if upload is None:
        raise ExcelImportError("upload_expired")
    return upload


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------
def _learned(coordinator: ArbeitszeitCoordinator) -> dict[str, dict[str, Any]]:
    stored = coordinator.storage.state.get("import_assignments") or {}
    return {"columns": stored.get("columns") or {}, "locations": stored.get("locations") or {}}


def _learned_roles(coordinator: ArbeitszeitCoordinator) -> dict[str, Role | None]:
    return {
        header: Role(role) if role else None
        for header, role in _learned(coordinator)["columns"].items()
    }


def _best_sheet(upload: Upload, learned: Mapping[str, Role | None]) -> int:
    """First sheet with recognisable sessions."""
    for index, sheet in enumerate(upload.sheets):
        layout = detect_layout(sheet.rows, learned)
        if not layout.missing() and read_timesheet(sheet.rows, layout).slots:
            return index
    return 0


def _layout(rows: Rows, learned: Mapping[str, Role | None], request: Request) -> Layout:
    automatic = detect_layout(rows, learned, request.header_row)
    if request.columns is None:
        return automatic
    columns: dict[Role, int] = {}
    for index, role in sorted(request.columns.items()):
        if role is not None:
            columns.setdefault(role, index)
    return Layout(automatic.header_row, columns)


def _location(label: str, *sources: Mapping[str, str | None]) -> str | None:
    """Location of a label; the first source that knows it wins."""
    key = normalize(label)
    for source in sources:
        if key in source:
            return source[key]
    found = LOCATION_BY_LABEL.get(key)
    return found.value if found else None


def build_plan(coordinator: ArbeitszeitCoordinator, upload: Upload, request: Request) -> Plan:
    """Compare the times of the file with the journal; writes nothing."""
    learned = _learned_roles(coordinator)
    index = request.sheet
    if index is None:
        index = _best_sheet(upload, learned)
    if not 0 <= index < len(upload.sheets):
        raise ExcelImportError("upload_expired")
    rows = upload.sheets[index].rows
    layout = _layout(rows, learned, request)
    timesheet = read_timesheet(rows, layout)
    chosen = {normalize(label): value for label, value in request.locations.items()}
    remembered = _learned(coordinator)["locations"]
    plan = Plan(
        sheet_index=index,
        rows=rows,
        layout=layout,
        automatic=detect_layout(rows, None, layout.header_row),
        days=[],
        issues=timesheet.issues,
        labels=[
            (label, count, _location(label, chosen, remembered))
            for label, count in count_labels(timesheet.slots)
        ],
        without_times=timesheet.without_times,
        repeated=timesheet.repeated,
    )
    now = dt_util.now()
    tz = coordinator.tz
    by_day: dict[date, list[Part]] = {}
    for slot in timesheet.slots:
        location = _location(slot.label, chosen, remembered)
        start, end = slot.start.replace(tzinfo=tz), slot.end.replace(tzinfo=tz)
        if location == SKIP:
            plan.skipped += 1
        elif location is None:
            plan.unassigned += 1
        elif end > now:
            plan.future += 1
        else:
            for number, (day, part_start, part_end) in enumerate(split_at_midnight(start, end, tz)):
                by_day.setdefault(day, []).append(
                    Part(day, part_start, part_end, Location(location), slot, number == 0)
                )
    plan.days = [_plan_day(coordinator, day, by_day[day]) for day in sorted(by_day)]
    return plan


def _plan_day(coordinator: ArbeitszeitCoordinator, day: date, parts: list[Part]) -> DayPlan:
    plan = DayPlan(day, parts, coordinator.ledger.sessions(day), "new")
    new = plan.new_parts()
    current = coordinator.open_session
    in_file = {p.key for p in parts}
    if not new:
        plan.status = "existing"
    elif current is not None and any(p.end > current.start for p in new):
        plan.status = "running"
    elif any(
        s.start < p.end and s.end > p.start
        for s in plan.existing
        if _key(s) not in in_file
        for p in new
    ):
        plan.status = "conflict"
    return plan


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------
def _show(value: Cell | None) -> str | None:
    """Text of an example cell."""
    if value is None:
        return None
    if isinstance(value, datetime):
        text = value.strftime("%d.%m.%Y %H:%M")
        return text.removesuffix(" 00:00")
    if isinstance(value, timedelta):
        minutes = int(value.total_seconds() // 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)[:60]


def _clock(value: datetime) -> str:
    return dt_util.as_local(value).strftime("%H:%M")


def _end_clock(start: datetime, end: datetime) -> str:
    """End of a day part; midnight is the end of the day."""
    text = _clock(end)
    return "24:00" if text == "00:00" and end > start else text


def preview(
    coordinator: ArbeitszeitCoordinator, upload: Upload, request: Request
) -> dict[str, Any]:
    """Everything the card shows before the import."""
    plan = build_plan(coordinator, upload, request)
    layout, rows = plan.layout, plan.rows
    roles = {index: role for role, index in layout.columns.items()}
    header = rows.get(layout.header_row, {}) if layout.header_row is not None else {}
    return {
        "upload_id": upload.id,
        "name": upload.name,
        "sheets": [s.name for s in upload.sheets],
        "sheet": plan.sheet_index,
        "header_row": layout.header_row,
        "events": layout.events,
        "columns": [
            {
                "index": index,
                "letter": column_letter(index),
                "header": header.get(index) if isinstance(header.get(index), str) else None,
                "example": _show(example(rows, layout.header_row, index)),
                "role": roles[index].value if index in roles else None,
            }
            for index in used_columns(rows, layout.header_row)
        ],
        "missing": [role.value for role in layout.missing()],
        "labels": [
            {"label": label, "count": count, "location": location}
            for label, count, location in plan.labels
        ],
        "days": [_preview_day(coordinator, d) for d in plan.days],
        "issues": [_preview_issue(i) for i in plan.issues],
        "future": plan.future,
        "skipped": plan.skipped,
        "unassigned": plan.unassigned,
        "without_times": plan.without_times,
        "repeated": plan.repeated,
    }


def _preview_day(coordinator: ArbeitszeitCoordinator, plan: DayPlan) -> dict[str, Any]:
    new = {id(p) for p in plan.new_parts()}
    return {
        "date": plan.day.isoformat(),
        "status": plan.status,
        # meal allowances need departure and return, which the file does not have
        "trip_missing": any(p.location == Location.BUSINESS_TRIP for p in plan.parts)
        and not coordinator.ledger.has_trip(plan.day),
        "sessions": [
            {
                "start": _clock(p.start),
                "end": _end_clock(p.start, p.end),
                "location": p.location.value,
                "break": p.slot.break_minutes if p.first else 0,
                "new": id(p) in new,
                "row": p.slot.row,
            }
            for p in plan.parts
        ],
        "existing": [
            {
                "start": _clock(s.start),
                "end": _end_clock(s.start, s.end),
                "location": s.location.value,
            }
            for s in plan.existing
        ],
    }


def _preview_issue(issue: Issue) -> dict[str, Any]:
    return {
        "code": issue.code.value,
        "row": issue.row,
        "date": issue.day.isoformat() if issue.day else None,
        "text": issue.text,
    }


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
def _entries_for(
    coordinator: ArbeitszeitCoordinator, plan: Plan, replaced_days: set[date]
) -> tuple[list[JournalEntry], list[JournalEntry]]:
    """New entries and the existing entries they replace."""
    added: list[JournalEntry] = []
    replaced: list[JournalEntry] = []
    has_breaks = Role.BREAK in plan.layout.columns
    for day_plan in plan.days:
        day = day_plan.day
        replacing = day_plan.status == "conflict" and day in replaced_days
        if day_plan.status != "new" and not replacing:
            continue
        parts = day_plan.new_parts()
        with_break = parts
        if replacing:
            in_file = {p.key for p in day_plan.parts}
            replaced.extend(s for s in day_plan.existing if _key(s) not in in_file)
            if has_breaks:  # otherwise the breaks entered by hand stay
                replaced.extend(coordinator.ledger.breaks(day))
                with_break = day_plan.parts
        for part in parts:
            added.append(
                SessionEntry(
                    day=day,
                    start=part.start,
                    end=part.end,
                    location=part.location,
                    source=Source.IMPORT,
                    source_end=Source.IMPORT,
                    note=part.slot.note or f"Import Zeile {part.slot.row}",
                )
            )
        added.extend(
            BreakEntry(
                day=day,
                minutes=part.slot.break_minutes,
                source=Source.IMPORT,
                note=f"Import Zeile {part.slot.row}",
            )
            for part in with_break
            if part.first and part.slot.break_minutes
        )
    return added, replaced


def _remember(coordinator: ArbeitszeitCoordinator, plan: Plan, request: Request) -> None:
    """Keep the assignments that differ from the automatic recognition."""
    stored = _learned(coordinator)
    columns, locations = dict(stored["columns"]), dict(stored["locations"])
    if request.columns is not None:
        chosen = {index: role for role, index in plan.layout.columns.items()}
        automatic = {index: role for role, index in plan.automatic.columns.items()}
        for index in used_columns(plan.rows, plan.layout.header_row):
            header = normalize(header_text(plan.rows, plan.layout.header_row, index))
            role = chosen.get(index)
            if role != automatic.get(index):
                columns[header] = role.value if role else None
            else:
                columns.pop(header, None)
    for label, value in request.locations.items():
        key = normalize(label)
        if value is None or value == _location(label):
            locations.pop(key, None)
        else:
            locations[key] = value
    coordinator.storage.state["import_assignments"] = {
        "columns": columns,
        "locations": locations,
    }


async def async_apply(
    coordinator: ArbeitszeitCoordinator, upload: Upload, request: Request, replace_days: set[date]
) -> dict[str, Any]:
    """Write the import; conflicts only for the days in ``replace_days``."""
    async with coordinator.write_lock:
        plan = build_plan(coordinator, upload, request)
        added, replaced = _entries_for(coordinator, plan, replace_days)
        _remember(coordinator, plan, request)
        if not added and not replaced:
            await coordinator.storage.async_save_state()
            return {"import": None}
        days = sorted({e.day for e in (*added, *replaced)})
        sessions = [e for e in added if isinstance(e, SessionEntry)]
        record = {
            "id": new_id(),
            "file": upload.name,
            "at": dt_util.utcnow().isoformat(),
            "first": days[0].isoformat(),
            "last": days[-1].isoformat(),
            "days": len(days),
            "sessions": len(sessions),
            "replaced": sum(1 for e in replaced if isinstance(e, SessionEntry)),
            "added_ids": [e.id for e in added],
            "replaced_ids": [e.id for e in replaced],
            "unclosed": [
                d.isoformat()
                for d in days
                if d < coordinator.today() and coordinator.ledger.closing(d) is None
            ],
            "undone": None,
        }
        voids = [
            VoidEntry(day=e.day, target=e.id, source=Source.IMPORT, note="Import") for e in replaced
        ]
        # The record comes first: an import can always be taken back, even if
        # Home Assistant stops while the journal is written.
        history = [*coordinator.storage.state.get("imports", []), record]
        coordinator.storage.state["imports"] = history[-MAX_HISTORY:]
        await coordinator.storage.async_save_state()
        await coordinator.async_append_import([*voids, *added])
    coordinator.publish()
    return {"import": _public(record)}


# ---------------------------------------------------------------------------
# History and undo
# ---------------------------------------------------------------------------
def _public(record: Mapping[str, Any]) -> dict[str, Any]:
    keys = ("id", "file", "at", "first", "last", "days", "sessions", "replaced", "undone")
    return {key: record.get(key) for key in keys}


def history(coordinator: ArbeitszeitCoordinator) -> list[dict[str, Any]]:
    """All remembered imports, newest first."""
    return [_public(r) for r in reversed(coordinator.storage.state.get("imports", []))]


def _restored(
    coordinator: ArbeitszeitCoordinator, ids: Iterable[str], removed: set[str]
) -> tuple[list[JournalEntry], int]:
    """Copies of replaced entries where their time is free again."""
    ledger = coordinator.ledger
    result: list[JournalEntry] = []
    blocked = 0
    for entry_id in ids:
        entry = ledger.get(entry_id)
        if not isinstance(entry, (SessionEntry, BreakEntry)):
            continue
        if isinstance(entry, SessionEntry):
            others = [s for s in ledger.sessions(entry.day) if s.id not in removed]
            current = coordinator.open_session
            if any(s.start < entry.end and s.end > entry.start for s in others) or (
                current is not None and entry.end > current.start
            ):
                blocked += 1
                continue
        copy = replace(entry, id=new_id(), created=dt_util.utcnow(), supersedes=None)
        result.append(copy)
        # an earlier import stays revocable although its entry has a new id
        for record in coordinator.storage.state["imports"]:
            record["added_ids"] = [copy.id if i == entry_id else i for i in record["added_ids"]]
    return result, blocked


async def async_undo(coordinator: ArbeitszeitCoordinator, import_id: str) -> dict[str, Any]:
    """Take back an import: remove its entries, restore what it replaced.

    Sessions the user corrected or removed since then keep the user's change.
    """
    async with coordinator.write_lock:
        records = coordinator.storage.state.get("imports", [])
        record = next((r for r in records if r["id"] == import_id), None)
        if record is None or record["undone"]:
            raise ExcelImportError("unknown_import")
        ledger = coordinator.ledger
        added = [e for i in record["added_ids"] if (e := ledger.get(i)) is not None]
        remaining = [e for e in added if ledger.is_effective(e.id)]
        voids: list[JournalEntry] = [
            VoidEntry(day=e.day, target=e.id, source=Source.IMPORT, note="Import rückgängig")
            for e in remaining
        ]
        restored, blocked = _restored(
            coordinator, record["replaced_ids"], {e.id for e in remaining}
        )
        await coordinator.async_revert_import(
            [*voids, *restored], [date.fromisoformat(d) for d in record["unclosed"]]
        )
        record["undone"] = dt_util.utcnow().isoformat()
        await coordinator.storage.async_save_state()
    coordinator.publish()
    return {
        "import": _public(record),
        "removed": sum(1 for e in remaining if isinstance(e, SessionEntry)),
        "restored": sum(1 for e in restored if isinstance(e, SessionEntry)),
        "changed": sum(1 for e in added if isinstance(e, SessionEntry))
        - sum(1 for e in remaining if isinstance(e, SessionEntry)),
        "blocked": blocked,
    }
