"""Journal entries (append-only) and runtime objects.

Every change is written as a new journal entry; nothing is ever edited in
place. Corrections reference the entry they replace (``supersedes``) or void
it (``VoidEntry``), so the full history stays visible (audit trail).
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date, datetime
from enum import StrEnum
from typing import Any, ClassVar, Self

from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import ulid_now

from .const import DayType, Location, Source


def new_id() -> str:
    """Return a new sortable unique id."""
    return ulid_now()


def _parse_datetime(value: Any) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    parsed = dt_util.parse_datetime(value)
    if parsed is None:
        raise ValueError(f"Invalid datetime: {value!r}")
    return parsed


def _parse_date(value: Any) -> date | None:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


class _Serializable:
    """Explicit (de)serialisation driven by class level field type maps."""

    _DATE_FIELDS: ClassVar[frozenset[str]] = frozenset()
    _DATETIME_FIELDS: ClassVar[frozenset[str]] = frozenset()
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {}

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON serialisable dict."""
        data: dict[str, Any] = {}
        for fld in fields(self):  # type: ignore[arg-type]
            value = getattr(self, fld.name)
            if isinstance(value, (datetime, date)):
                value = value.isoformat()
            elif isinstance(value, StrEnum):
                value = value.value
            elif isinstance(value, tuple):
                value = list(value)
            data[fld.name] = value
        return data

    @classmethod
    def _convert(cls, data: dict[str, Any]) -> dict[str, Any]:
        known = {fld.name for fld in fields(cls)}  # type: ignore[arg-type]
        values: dict[str, Any] = {}
        for key, value in data.items():
            if key not in known:
                continue
            if key in cls._DATE_FIELDS:
                value = _parse_date(value)
            elif key in cls._DATETIME_FIELDS:
                value = _parse_datetime(value)
            elif key in cls._ENUM_FIELDS and value is not None:
                value = cls._ENUM_FIELDS[key](value)
            values[key] = value
        return values

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Create an instance from a dict written by ``to_dict``."""
        return cls(**cls._convert(data))


# ---------------------------------------------------------------------------
# Journal entries
# ---------------------------------------------------------------------------
@dataclass(kw_only=True)
class JournalEntry(_Serializable):
    """Common fields of all journal entries."""

    KIND: ClassVar[str] = ""

    id: str = field(default_factory=new_id)
    day: date  # local calendar day the entry belongs to (decides the journal year)
    created: datetime = field(default_factory=dt_util.utcnow)
    source: Source = Source.SYSTEM
    note: str | None = None

    _DATE_FIELDS = frozenset({"day"})
    _DATETIME_FIELDS = frozenset({"created"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {"source": Source}

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON serialisable dict including the entry kind."""
        return {"kind": self.KIND, **super().to_dict()}


@dataclass(kw_only=True)
class SessionEntry(JournalEntry):
    """A completed work session within one calendar day."""

    KIND: ClassVar[str] = "session"

    start: datetime
    end: datetime
    location: Location
    source_end: Source | None = None
    supersedes: str | None = None

    _DATETIME_FIELDS = frozenset({"created", "start", "end"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "source": Source,
        "source_end": Source,
        "location": Location,
    }


@dataclass(kw_only=True)
class VoidEntry(JournalEntry):
    """Removes another entry (session or break) from the projection."""

    KIND: ClassVar[str] = "void"

    target: str


@dataclass(kw_only=True)
class DiscardedSessionEntry(JournalEntry):
    """A running session that was discarded (e.g. a wrong stamp); no working time."""

    KIND: ClassVar[str] = "discarded_session"

    start: datetime
    end: datetime
    location: Location
    session_id: str
    session_source: Source | None = None

    _DATETIME_FIELDS = frozenset({"created", "start", "end"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "source": Source,
        "session_source": Source,
        "location": Location,
    }


@dataclass(kw_only=True)
class BreakEntry(JournalEntry):
    """A manually entered break; either a time range or a duration."""

    KIND: ClassVar[str] = "break"

    minutes: int
    start: datetime | None = None
    end: datetime | None = None
    supersedes: str | None = None

    _DATETIME_FIELDS = frozenset({"created", "start", "end"})


@dataclass(kw_only=True)
class DayTypeEntry(JournalEntry):
    """Day type set by the user or derived from a calendar.

    ``day_type`` ``None`` means automatic (derived from the sessions).
    Entries with source ``calendar`` form a separate track; a manual choice
    always wins over the calendar. The other fields belong to that track.
    """

    KIND: ClassVar[str] = "day_type"

    day_type: DayType | None = None
    holiday: str | None = None  # name of the public holiday
    day_off: str | None = None  # name of a day off every year (option)
    no_workday: bool = False  # the workday sensor was off on a configured weekday

    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "source": Source,
        "day_type": DayType,
    }


@dataclass(kw_only=True)
class DayFlagEntry(JournalEntry):
    """Per day flags. ``company_car_used`` ``None`` means automatic."""

    KIND: ClassVar[str] = "day_flag"

    company_car_used: bool | None = None


class CarEvent(StrEnum):
    """Company car event at the office."""

    ARRIVE = "arrive"
    LEAVE = "leave"


@dataclass(kw_only=True)
class CarEventEntry(JournalEntry):
    """Company car arrived at or left the office (from the car's tracker)."""

    KIND: ClassVar[str] = "car_event"

    event: CarEvent
    at: datetime

    _DATETIME_FIELDS = frozenset({"created", "at"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "source": Source,
        "event": CarEvent,
    }


@dataclass(kw_only=True)
class OdometerEntry(JournalEntry):
    """Odometer reading of the company car."""

    KIND: ClassVar[str] = "odometer"

    at: datetime
    value_km: float

    _DATETIME_FIELDS = frozenset({"created", "at"})


@dataclass(kw_only=True)
class DayClosingEntry(JournalEntry):
    """Snapshot of a day written at the daily closing (and on re-closing)."""

    KIND: ClassVar[str] = "closing"

    revision: int = 1
    day_type: DayType = DayType.FREE
    overridden_day_type: DayType | None = None
    scheduled_workday: bool = False  # configured weekday and no holiday
    holiday: str | None = None
    gross_minutes: int = 0
    gap_minutes: int = 0
    manual_break_minutes: int = 0
    deduction_minutes: int = 0
    net_minutes: int = 0
    target_minutes: int = 0
    session_count: int = 0
    company_car_used: bool | None = None
    company_car_reason: str | None = None
    odometer_start: float | None = None
    odometer_end: float | None = None
    car_arrival: datetime | None = None
    car_departure: datetime | None = None
    unconfirmed_suggestions: int = 0

    _DATETIME_FIELDS = frozenset({"created", "car_arrival", "car_departure"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "source": Source,
        "day_type": DayType,
        "overridden_day_type": DayType,
    }

    @property
    def saldo_minutes(self) -> int:
        """Difference between net work time and target."""
        return self.net_minutes - self.target_minutes


@dataclass(kw_only=True)
class TripEntry(JournalEntry):
    """A business trip from departure to return (for the meal allowances).

    ``day`` is the day of departure. ``None`` values mean automatic:
    ``overnight`` from the dates, ``meals`` and ``reimbursed`` from the options.
    ``meals`` maps ISO dates to the provided meals ("f", "m", "a").
    ``places`` maps ISO dates to the place of work (town, with an optional
    addition by the user), ``streets`` to the street there; days without a
    known place are missing. ``unlimited`` exempts the trip from the
    three-month limit.
    """

    KIND: ClassVar[str] = "trip"

    start: datetime
    end: datetime
    overnight: bool | None = None
    meals: dict[str, str] | None = None
    reimbursed: float | None = None
    places: dict[str, str] | None = None
    streets: dict[str, str] | None = None
    unlimited: bool = False
    supersedes: str | None = None

    _DATETIME_FIELDS = frozenset({"created", "start", "end"})


ENTRY_TYPES: dict[str, type[JournalEntry]] = {
    cls.KIND: cls
    for cls in (
        SessionEntry,
        VoidEntry,
        DiscardedSessionEntry,
        BreakEntry,
        DayTypeEntry,
        DayFlagEntry,
        CarEventEntry,
        OdometerEntry,
        DayClosingEntry,
        TripEntry,
    )
}


def entry_from_dict(data: dict[str, Any]) -> JournalEntry:
    """Create the matching entry class from a stored dict."""
    kind = data.get("kind")
    cls = ENTRY_TYPES.get(kind or "")
    if cls is None:
        raise ValueError(f"Unknown journal entry kind: {kind!r}")
    return cls.from_dict(data)


# ---------------------------------------------------------------------------
# Runtime objects (kept in the state store)
# ---------------------------------------------------------------------------
@dataclass(kw_only=True)
class OpenSession(_Serializable):
    """The currently running session."""

    id: str = field(default_factory=new_id)
    start: datetime
    location: Location
    source: Source

    _DATETIME_FIELDS = frozenset({"start"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "location": Location,
        "source": Source,
    }


@dataclass(kw_only=True)
class OpenTrip(_Serializable):
    """The business trip in progress (written as ``TripEntry`` on return).

    ``stops`` are the addresses of the company car in the order they were
    reached (``[ISO time, address]``, empty while driving), ``places`` the
    places entered by the user per ISO date (empty: no place).
    """

    id: str = field(default_factory=new_id)
    start: datetime
    source: Source
    stops: list[list[str]] = field(default_factory=list)
    places: dict[str, str] = field(default_factory=dict)

    _DATETIME_FIELDS = frozenset({"start"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {"source": Source}


class SuggestionKind(StrEnum):
    """What a suggestion proposes."""

    START = "start"  # clock in (also: change of location)
    STOP = "stop"  # clock out
    FORGOTTEN = "forgotten"  # session still open in the evening
    EVENING = "evening"  # evening check of the day


class SuggestionStatus(StrEnum):
    """State of a suggestion."""

    OPEN = "open"
    CONFIRMED = "confirmed"
    IGNORED = "ignored"
    EXPIRED = "expired"  # still open at the end of the day ("unbestätigt")
    OBSOLETE = "obsolete"  # no longer applicable (e.g. stamped another way)


@dataclass(kw_only=True)
class Suggestion(_Serializable):
    """A stamp proposal waiting for confirmation."""

    id: str = field(default_factory=new_id)
    kind: SuggestionKind
    day: date
    detector: Source
    proposed_at: datetime
    location: Location | None = None
    # On a change of location: end of the previous session (last event there)
    previous_end: datetime | None = None
    previous_event: str | None = None
    # Triggering event (e.g. "laptop_online") and its time
    event: str | None = None
    event_at: datetime | None = None
    # Free text detail (e.g. the calendar entry of a business trip)
    detail: str | None = None
    # Session the suggestion refers to (forgotten clock-out)
    session_id: str | None = None
    created: datetime = field(default_factory=dt_util.utcnow)
    status: SuggestionStatus = SuggestionStatus.OPEN
    reminded: bool = False
    # Sent with buttons (only while the person is at home)
    actionable: bool = False
    # Pending follow-up question: "location", "end_choice", "time_error", "ranges_error"
    awaiting: str | None = None
    # Text of an invalid input, shown in the error notification
    invalid_input: str | None = None

    _DATE_FIELDS = frozenset({"day"})
    _DATETIME_FIELDS = frozenset({"proposed_at", "previous_end", "event_at", "created"})
    _ENUM_FIELDS: ClassVar[dict[str, type[StrEnum]]] = {
        "kind": SuggestionKind,
        "detector": Source,
        "location": Location,
        "status": SuggestionStatus,
    }

    @property
    def short_id(self) -> str:
        """Short id used in notification action identifiers."""
        return self.id[-8:]
