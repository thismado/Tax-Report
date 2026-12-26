"""Import of old data: the CSV files written by the former YAML package.

Sessions: ``Datum;Start;Ende;Minuten;Ort`` (one line per session, the date is
the day of clocking out, so ``Ende < Start`` means the session began the day
before). Days: ``Datum;Tagestyp;Stunden;Kilometerstand``.

Header lines (also those of the HA "File" notify service) are skipped. The
import is idempotent: sessions and values that already exist are skipped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN, IMPORT_DIR, DayType, Location, Source
from .logic.split import combine_local, split_at_midnight
from .logic.time_input import parse_time_input
from .models import DayTypeEntry, JournalEntry, OdometerEntry, SessionEntry

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitCoordinator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

LOCATION_BY_LABEL = {
    "homeoffice": Location.HOMEOFFICE,
    "büro": Location.OFFICE,
    "buero": Location.OFFICE,
    "office": Location.OFFICE,
    "dienstreise": Location.BUSINESS_TRIP,
    "business_trip": Location.BUSINESS_TRIP,
}
DAY_TYPE_BY_LABEL = {
    "frei": DayType.FREE,
    "free": DayType.FREE,
    "homeoffice": DayType.HOMEOFFICE,
    "büro": DayType.OFFICE,
    "buero": DayType.OFFICE,
    "office": DayType.OFFICE,
    "dienstreise": DayType.BUSINESS_TRIP,
    "business_trip": DayType.BUSINESS_TRIP,
    "urlaub": DayType.VACATION,
    "vacation": DayType.VACATION,
    "krank": DayType.SICK,
    "sick": DayType.SICK,
    "feiertag": DayType.HOLIDAY,
    "holiday": DayType.HOLIDAY,
}

FORMAT_SESSIONS = "sessions"
FORMAT_DAYS = "days"


@dataclass(slots=True)
class ImportResult:
    """Counters of an import."""

    format: str | None = None
    sessions: int = 0
    day_types: int = 0
    odometer: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)

    def as_response(self) -> dict[str, Any]:
        """Service response."""
        return {
            "format": self.format,
            "sitzungen": self.sessions,
            "tagestypen": self.day_types,
            "kilometerstaende": self.odometer,
            "uebersprungen": self.skipped,
            "fehler": self.errors[:50],
        }


def _error(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders
    )


def resolve_path(coordinator: ArbeitszeitCoordinator, name: str) -> Path:
    """File in the import folder, or an absolute path allowed by HA."""
    hass = coordinator.hass
    if "/" not in name and "\\" not in name:
        if name in ("", ".", ".."):
            raise _error("invalid_file_name", file=name)
        return Path(hass.config.path(IMPORT_DIR)) / name
    path = Path(name)
    if not path.is_absolute() or not hass.config.is_allowed_path(str(path)):
        raise _error("invalid_file_name", file=name)
    return path


def read_lines(path: Path) -> list[str] | None:
    """Read the file (executor); ``None`` if it does not exist."""
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8-sig", errors="replace").splitlines()


def _fields(line: str) -> list[str]:
    return [part.strip() for part in line.split(";")]


def detect_format(lines: list[str]) -> str | None:
    """Sessions or days, from the first data line."""
    for line in lines:
        parts = _fields(line)
        if not parts or not _DATE_RE.match(parts[0]):
            continue
        if len(parts) >= 5 and parse_time_input(parts[1]) and parse_time_input(parts[2]):
            return FORMAT_SESSIONS
        if len(parts) >= 2 and parts[1].lower() in DAY_TYPE_BY_LABEL:
            return FORMAT_DAYS
        return None
    return None


def _parse_float(value: str) -> float | None:
    try:
        return float(value.replace(",", "."))
    except ValueError:
        return None


def parse_sessions(
    coordinator: ArbeitszeitCoordinator, lines: list[str], result: ImportResult
) -> list[SessionEntry]:
    """Session entries from the session CSV."""
    tz = coordinator.tz
    ledger = coordinator.ledger
    pending: dict[date, list[tuple[datetime, datetime]]] = {}
    entries: list[SessionEntry] = []
    for number, line in enumerate(lines, start=1):
        parts = _fields(line)
        if not parts or not _DATE_RE.match(parts[0]):
            continue
        if len(parts) < 5:
            result.errors.append(f"Zeile {number}: zu wenige Spalten")
            continue
        try:
            day = date.fromisoformat(parts[0])
        except ValueError:
            result.errors.append(f"Zeile {number}: Datum {parts[0]}")
            continue
        start_t, end_t = parse_time_input(parts[1]), parse_time_input(parts[2])
        location = LOCATION_BY_LABEL.get(parts[4].lower())
        if start_t is None or end_t is None or location is None:
            result.errors.append(f"Zeile {number}: {line.strip()}")
            continue
        start_day = day - timedelta(days=1) if end_t < start_t else day
        start = combine_local(start_day, start_t, tz)
        end = combine_local(day, end_t, tz)
        if end <= start:
            result.skipped += 1
            continue
        parts_of_day = split_at_midnight(start, end, tz)
        new: list[SessionEntry] = []
        overlap = False
        for part_day, part_start, part_end in parts_of_day:
            key = (part_start, part_end)
            spans = [(s.start, s.end) for s in ledger.sessions(part_day)]
            spans += pending.get(part_day, [])
            if key in spans:
                continue
            if any(
                other_start < part_end and other_end > part_start
                for other_start, other_end in spans
            ):
                overlap = True
                break
            new.append(
                SessionEntry(
                    day=part_day,
                    start=part_start,
                    end=part_end,
                    location=location,
                    source=Source.IMPORT,
                    source_end=Source.IMPORT,
                    note=f"Import Zeile {number}",
                )
            )
        if overlap:
            result.errors.append(f"Zeile {number}: überschneidet vorhandene Sitzung")
            continue
        if not new:
            result.skipped += 1
            continue
        for entry in new:
            pending.setdefault(entry.day, []).append((entry.start, entry.end))
        entries.extend(new)
        result.sessions += 1
    return entries


def parse_days(
    coordinator: ArbeitszeitCoordinator, lines: list[str], result: ImportResult
) -> list[JournalEntry]:
    """Day types (vacation, sick, work types) and odometer readings from the day CSV.

    "Frei" was the daily default of the YAML package and is not imported.
    """
    tz = coordinator.tz
    ledger = coordinator.ledger
    entries: list[JournalEntry] = []
    for number, line in enumerate(lines, start=1):
        parts = _fields(line)
        if not parts or not _DATE_RE.match(parts[0]):
            continue
        try:
            day = date.fromisoformat(parts[0])
        except ValueError:
            result.errors.append(f"Zeile {number}: Datum {parts[0]}")
            continue
        day_type = DAY_TYPE_BY_LABEL.get(parts[1].lower()) if len(parts) > 1 else None
        if day_type is None:
            result.errors.append(f"Zeile {number}: Tagestyp {parts[1] if len(parts) > 1 else ''}")
            continue
        if day_type != DayType.FREE and ledger.user_day_type(day) != day_type:
            entries.append(
                DayTypeEntry(
                    day=day, day_type=day_type, source=Source.IMPORT, note=f"Import Zeile {number}"
                )
            )
            result.day_types += 1
        elif day_type != DayType.FREE:
            result.skipped += 1
        if len(parts) > 3 and (km := _parse_float(parts[3])) is not None:
            if km in {r.value_km for r in ledger.odometer_readings(day)}:
                result.skipped += 1
            else:
                entries.append(
                    OdometerEntry(
                        day=day,
                        at=combine_local(day, time(23, 55), tz),
                        value_km=km,
                        source=Source.IMPORT,
                    )
                )
                result.odometer += 1
    return entries


async def async_import(coordinator: ArbeitszeitCoordinator, name: str) -> dict[str, Any]:
    """Import a CSV file of the YAML package."""
    path = resolve_path(coordinator, name)
    lines = await coordinator.hass.async_add_executor_job(read_lines, path)
    if lines is None:
        raise _error("file_not_found", file=str(path))
    result = ImportResult(format=detect_format(lines))
    if result.format == FORMAT_SESSIONS:
        entries: list[JournalEntry] = list(parse_sessions(coordinator, lines, result))
    elif result.format == FORMAT_DAYS:
        entries = parse_days(coordinator, lines, result)
    else:
        raise _error("unknown_csv_format", file=path.name)
    if entries:
        await coordinator.async_import_entries(entries)
    return result.as_response()
