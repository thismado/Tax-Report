"""Projection of the journal: effective sessions, day types and day summaries."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import NamedTuple

from .const import DayType, Location, Source
from .logic.breaks import BreakRule, WorkTime, compute_work_time
from .logic.day_type import resolve_day_type
from .logic.split import local_midnight
from .logic.travel import local_dates
from .models import (
    BreakEntry,
    CarEvent,
    CarEventEntry,
    DayClosingEntry,
    DayFlagEntry,
    DayTypeEntry,
    JournalEntry,
    OdometerEntry,
    OpenSession,
    SessionEntry,
    TripEntry,
    VoidEntry,
)

# Reasons for the company car flag of an office day
CAR_REASON_MANUAL = "manual"
CAR_REASON_TRACKER = "car_tracker"
CAR_REASON_ODOMETER = "odometer"
CAR_REASON_DEFAULT = "default"


class Span(NamedTuple):
    """A session within a day (``session_id`` of the journal or the open session)."""

    start: datetime
    end: datetime
    location: Location
    session_id: str
    is_open: bool = False


@dataclass(frozen=True, slots=True)
class DaySettings:
    """Settings that influence the evaluation of a day."""

    break_rule: BreakRule = field(default_factory=BreakRule)
    target_minutes: int = 480
    distance_km: int = 0


@dataclass(frozen=True, slots=True)
class DaySummary:
    """Evaluation of one calendar day."""

    day: date
    day_type: DayType
    overridden_day_type: DayType | None
    manual_day_type: DayType | None  # user choice or calendar, None = automatic
    work: WorkTime
    sessions: tuple[Span, ...]
    open_since: datetime | None
    holiday: str | None
    company_car_used: bool | None  # only for office days
    company_car_reason: str | None
    car_arrival: datetime | None
    car_departure: datetime | None
    odometer_start: float | None
    odometer_end: float | None
    trip_id: str | None = None  # business trip touching the day (open trip: its id)

    @property
    def net_minutes(self) -> int:
        """Net working time."""
        return self.work.net_minutes

    @property
    def is_work_day(self) -> bool:
        """Whether the day counts as a working day (any work type)."""
        return self.day_type in (DayType.HOMEOFFICE, DayType.OFFICE, DayType.BUSINESS_TRIP)

    @property
    def company_car_trip(self) -> bool:
        """Office day on which the company car was used."""
        return self.day_type == DayType.OFFICE and bool(self.company_car_used)


def target_for_day(day_type: DayType, scheduled_workday: bool, target_minutes: int) -> int:
    """Daily target: only on scheduled workdays; holidays, vacation and sick days are neutral.

    A day marked as *free* on a scheduled workday (e.g. a flexitime day off)
    keeps its target and therefore reduces the balance.
    """
    if not scheduled_workday:
        return 0
    if day_type in (DayType.VACATION, DayType.SICK, DayType.HOLIDAY):
        return 0
    return target_minutes


@dataclass(frozen=True, slots=True)
class YearCounts:
    """Counters of a year used for the tax evaluation."""

    home_office_days: int = 0
    office_days: int = 0
    company_car_trips: int = 0
    business_trip_days: int = 0
    vacation_days: int = 0
    sick_days: int = 0


class Ledger:
    """In-memory index of the journal."""

    def __init__(self, tz: tzinfo, entries: Iterable[JournalEntry] = ()) -> None:
        """Build the index."""
        self._tz = tz
        self._entries: dict[str, JournalEntry] = {}
        self._by_day: dict[date, list[JournalEntry]] = defaultdict(list)
        self._superseded: set[str] = set()
        self._voided: set[str] = set()
        self._cache: dict[date, tuple[DaySettings, DaySummary]] = {}
        self._trip_days: dict[date, str] | None = None  # index, rebuilt on demand
        self._open_trip: tuple[str, date] | None = None  # (id, first day)
        self.extend(entries)

    # ------------------------------------------------------------------
    # Index maintenance
    # ------------------------------------------------------------------
    def set_timezone(self, tz: tzinfo) -> None:
        """Change the time zone (clears cached summaries)."""
        self._tz = tz
        self._cache.clear()
        self._trip_days = None

    def invalidate(self) -> None:
        """Drop cached summaries (e.g. after a settings change)."""
        self._cache.clear()

    def _days_of(self, entry: JournalEntry) -> set[date]:
        """Days whose evaluation depends on ``entry`` (a trip: all its days)."""
        if isinstance(entry, TripEntry):
            return set(local_dates(entry.start, entry.end, self._tz))
        return {entry.day}

    def add(self, entry: JournalEntry) -> set[date]:
        """Add an entry; returns the days whose evaluation changed."""
        self._entries[entry.id] = entry
        self._by_day[entry.day].append(entry)
        changed = self._days_of(entry)
        target_id: str | None = None
        if isinstance(entry, VoidEntry):
            self._voided.add(entry.target)
            target_id = entry.target
        elif isinstance(entry, (SessionEntry, BreakEntry, TripEntry)) and entry.supersedes:
            self._superseded.add(entry.supersedes)
            target_id = entry.supersedes
        target = self._entries.get(target_id) if target_id else None
        if target is not None:
            changed |= self._days_of(target)
        if isinstance(entry, TripEntry) or isinstance(target, TripEntry):
            self._trip_days = None
        for day in changed:
            self._cache.pop(day, None)
        return changed

    def extend(self, entries: Iterable[JournalEntry]) -> set[date]:
        """Add several entries."""
        changed: set[date] = set()
        for entry in entries:
            changed |= self.add(entry)
        return changed

    def get(self, entry_id: str) -> JournalEntry | None:
        """Return an entry by id."""
        return self._entries.get(entry_id)

    def is_effective(self, entry_id: str) -> bool:
        """Whether an entry is neither superseded nor voided."""
        return entry_id not in self._superseded and entry_id not in self._voided

    def days(self) -> list[date]:
        """All days with journal entries, sorted."""
        return sorted(day for day, items in self._by_day.items() if items)

    def entries_for_day(self, day: date) -> list[JournalEntry]:
        """All entries of a day in the order they were written."""
        return list(self._by_day.get(day, ()))

    # ------------------------------------------------------------------
    # Effective values of a day
    # ------------------------------------------------------------------
    def sessions(self, day: date) -> list[SessionEntry]:
        """Effective sessions of a day, sorted by start."""
        items = [
            e
            for e in self._by_day.get(day, ())
            if isinstance(e, SessionEntry) and self.is_effective(e.id)
        ]
        return sorted(items, key=lambda e: e.start)

    def trips(self) -> list[TripEntry]:
        """Effective business trips, sorted by departure."""
        items = [
            e
            for e in self._entries.values()
            if isinstance(e, TripEntry) and self.is_effective(e.id)
        ]
        return sorted(items, key=lambda e: e.start)

    def trip_for_day(self, day: date) -> TripEntry | None:
        """The effective business trip touching ``day`` (the open trip is not included)."""
        if self._trip_days is None:
            index: dict[date, str] = {}
            for trip in self.trips():
                for trip_day in local_dates(trip.start, trip.end, self._tz):
                    index.setdefault(trip_day, trip.id)
            self._trip_days = index
        trip_id = self._trip_days.get(day)
        entry = self._entries.get(trip_id) if trip_id else None
        return entry if isinstance(entry, TripEntry) else None

    def has_trip(self, day: date) -> bool:
        """Whether a business trip (also the one in progress) touches ``day``."""
        return self._trip_id(day) is not None

    def set_open_trip(self, trip_id: str | None, start: datetime | None) -> set[date]:
        """Register the trip in progress (``None``: none); returns the affected days."""
        old = self._open_trip
        self._open_trip = (
            (trip_id, start.astimezone(self._tz).date()) if trip_id and start else None
        )
        if old == self._open_trip:
            return set()
        first = min(x[1] for x in (old, self._open_trip) if x is not None)
        changed = {day for day in self._cache if day >= first}
        for day in changed:
            self._cache.pop(day, None)
        return changed

    def _trip_id(self, day: date) -> str | None:
        if (trip := self.trip_for_day(day)) is not None:
            return trip.id
        if self._open_trip is not None and day >= self._open_trip[1]:
            return self._open_trip[0]
        return None

    def breaks(self, day: date) -> list[BreakEntry]:
        """Effective manual breaks of a day."""
        return [
            e
            for e in self._by_day.get(day, ())
            if isinstance(e, BreakEntry) and self.is_effective(e.id)
        ]

    def _latest(self, day: date, cls: type, *, calendar: bool | None = None) -> JournalEntry | None:
        latest: JournalEntry | None = None
        for entry in self._by_day.get(day, ()):
            if not isinstance(entry, cls):
                continue
            if calendar is not None and (entry.source == Source.CALENDAR) != calendar:
                continue
            latest = entry
        return latest

    def user_day_type(self, day: date) -> DayType | None:
        """Day type chosen by the user (``None`` = automatic)."""
        entry = self._latest(day, DayTypeEntry, calendar=False)
        return entry.day_type if isinstance(entry, DayTypeEntry) else None

    def calendar_entry(self, day: date) -> DayTypeEntry | None:
        """Latest entry of the calendar track (absences, holidays, days off)."""
        entry = self._latest(day, DayTypeEntry, calendar=True)
        return entry if isinstance(entry, DayTypeEntry) else None

    def manual_day_type(self, day: date) -> DayType | None:
        """User choice, else calendar derived type, else ``None`` (automatic)."""
        if (user := self.user_day_type(day)) is not None:
            return user
        cal = self.calendar_entry(day)
        return cal.day_type if cal else None

    def holiday(self, day: date) -> str | None:
        """Name of the holiday (calendar) or of the day off every year (option)."""
        cal = self.calendar_entry(day)
        return (cal.holiday or cal.day_off) if cal else None

    def no_workday(self, day: date) -> bool:
        """Whether the workday sensor reported a day off on a configured weekday."""
        cal = self.calendar_entry(day)
        return cal is not None and cal.no_workday

    def is_holiday(self, day: date) -> bool:
        """Whether the day is a holiday: set by the user, recorded or by the sensor."""
        return (
            self.user_day_type(day) == DayType.HOLIDAY
            or self.holiday(day) is not None
            or self.no_workday(day)
        )

    def company_car_flag(self, day: date) -> bool | None:
        """Explicit company car flag (``None`` = automatic)."""
        entry = self._latest(day, DayFlagEntry)
        return entry.company_car_used if isinstance(entry, DayFlagEntry) else None

    def car_events(self, day: date) -> list[CarEventEntry]:
        """Company car events at the office, sorted by time."""
        items = [e for e in self._by_day.get(day, ()) if isinstance(e, CarEventEntry)]
        return sorted(items, key=lambda e: e.at)

    def car_arrival(self, day: date) -> datetime | None:
        """First arrival of the company car at the office."""
        arrivals = [e.at for e in self.car_events(day) if e.event == CarEvent.ARRIVE]
        return arrivals[0] if arrivals else None

    def car_departure(self, day: date) -> datetime | None:
        """Last departure of the company car from the office."""
        departures = [e.at for e in self.car_events(day) if e.event == CarEvent.LEAVE]
        return departures[-1] if departures else None

    def odometer_readings(self, day: date) -> list[OdometerEntry]:
        """Odometer readings of a day, sorted by time."""
        items = [e for e in self._by_day.get(day, ()) if isinstance(e, OdometerEntry)]
        return sorted(items, key=lambda e: e.at)

    def closing(self, day: date) -> DayClosingEntry | None:
        """Latest closing record of a day (an undone import voids its closings)."""
        closings = [
            e
            for e in self._by_day.get(day, ())
            if isinstance(e, DayClosingEntry) and e.id not in self._voided
        ]
        return max(closings, key=lambda e: e.revision) if closings else None

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------
    def _open_part(
        self, day: date, open_session: OpenSession | None, now: datetime | None
    ) -> tuple[datetime, datetime] | None:
        if open_session is None or now is None:
            return None
        day_start = local_midnight(day, self._tz)
        day_end = local_midnight(day + timedelta(days=1), self._tz)
        start = max(open_session.start, day_start)
        end = min(now, day_end)
        # A session that just started (zero length) still marks the day.
        if end < start or start >= day_end:
            return None
        return start, end

    def _company_car(
        self, day: date, day_type: DayType, distance_km: int
    ) -> tuple[bool | None, str | None]:
        if day_type != DayType.OFFICE:
            return None, None
        flag = self.company_car_flag(day)
        if flag is not None:
            return flag, CAR_REASON_MANUAL
        if self.car_arrival(day) is not None:
            return True, CAR_REASON_TRACKER
        readings = self.odometer_readings(day)
        if (
            distance_km > 0
            and len(readings) >= 2
            and readings[-1].value_km - readings[0].value_km >= distance_km
        ):
            return True, CAR_REASON_ODOMETER
        return True, CAR_REASON_DEFAULT

    def summarize(
        self,
        day: date,
        settings: DaySettings,
        open_session: OpenSession | None = None,
        now: datetime | None = None,
    ) -> DaySummary:
        """Evaluate a day (including the running part of an open session)."""
        open_part = self._open_part(day, open_session, now)
        if open_part is None and (cached := self._cache.get(day)) and cached[0] == settings:
            return cached[1]

        sessions = self.sessions(day)
        spans: list[Span] = [Span(s.start, s.end, s.location, s.id) for s in sessions]
        if open_part is not None and open_session is not None:
            spans.append(
                Span(open_part[0], open_part[1], open_session.location, open_session.id, True)
            )
        spans.sort(key=lambda s: s.start)

        manual_break = sum(max(0, b.minutes) for b in self.breaks(day))
        work = compute_work_time(
            [(s.start, s.end) for s in spans], manual_break, settings.break_rule
        )

        manual = self.manual_day_type(day)
        trip_id = self._trip_id(day)
        resolved = resolve_day_type(
            (s.location for s in spans), manual, trip_id is not None, self.is_holiday(day)
        )
        car_used, car_reason = self._company_car(day, resolved.day_type, settings.distance_km)
        readings = self.odometer_readings(day)

        summary = DaySummary(
            day=day,
            day_type=resolved.day_type,
            overridden_day_type=resolved.overridden,
            manual_day_type=manual,
            work=work,
            sessions=tuple(spans),
            open_since=open_session.start if open_part is not None and open_session else None,
            holiday=self.holiday(day),
            company_car_used=car_used,
            company_car_reason=car_reason,
            car_arrival=self.car_arrival(day),
            car_departure=self.car_departure(day),
            odometer_start=readings[0].value_km if readings else None,
            odometer_end=readings[-1].value_km if readings else None,
            trip_id=trip_id,
        )
        if open_part is None:
            self._cache[day] = (settings, summary)
        return summary

    def year_counts(
        self,
        year: int,
        settings: DaySettings,
        scheduled: Callable[[date], bool],
        until: date | None = None,
        open_session: OpenSession | None = None,
        now: datetime | None = None,
    ) -> YearCounts:
        """Count day types of ``year`` (up to and including ``until``).

        Only scheduled workdays take a vacation day; weekends and holidays
        within a vacation do not. The closing record knows the workdays of
        that time, ``scheduled`` answers for days without one. Sick days are
        calendar days.
        """
        counts = defaultdict(int)
        days = {d for d in self.days() if d.year == year}
        if open_session is not None and now is not None:
            today = now.astimezone(self._tz).date()
            if today.year == year:
                days.add(today)
        for day in days:
            if until is not None and day > until:
                continue
            summary = self.summarize(day, settings, open_session, now)
            match summary.day_type:
                case DayType.HOMEOFFICE:
                    counts["home_office_days"] += 1
                case DayType.OFFICE:
                    counts["office_days"] += 1
                    if summary.company_car_trip:
                        counts["company_car_trips"] += 1
                case DayType.BUSINESS_TRIP:
                    counts["business_trip_days"] += 1
                case DayType.VACATION:
                    closing = self.closing(day)
                    if closing.scheduled_workday if closing else scheduled(day):
                        counts["vacation_days"] += 1
                case DayType.SICK:
                    counts["sick_days"] += 1
        return YearCounts(**counts)

    def closed_saldo(self, start: date, end: date) -> int:
        """Sum of the balance of all closed days in ``start``..``end``."""
        total = 0
        day = start
        while day <= end:
            if (closing := self.closing(day)) is not None:
                total += closing.saldo_minutes
            day += timedelta(days=1)
        return total

    def closed_days(self, start: date, end: date) -> list[DayClosingEntry]:
        """Closing records of all days in ``start``..``end`` that have one."""
        result: list[DayClosingEntry] = []
        day = start
        while day <= end:
            if (closing := self.closing(day)) is not None:
                result.append(closing)
            day += timedelta(days=1)
        return result
