"""Tests for the journal projection."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from custom_components.arbeitszeit_steuer.const import DayType, Location, Source
from custom_components.arbeitszeit_steuer.ledger import (
    CAR_REASON_DEFAULT,
    CAR_REASON_MANUAL,
    CAR_REASON_TRACKER,
    DaySettings,
    Ledger,
    target_for_day,
)
from custom_components.arbeitszeit_steuer.models import (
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
    VoidEntry,
)

TZ = ZoneInfo("Europe/Berlin")
DAY = date(2026, 3, 2)  # Monday
SETTINGS = DaySettings(distance_km=25)


def _at(h: int, m: int = 0, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=TZ)


def _session(h1, m1, h2, m2, loc=Location.HOMEOFFICE, day=DAY, **kw) -> SessionEntry:
    return SessionEntry(day=day, start=_at(h1, m1, day), end=_at(h2, m2, day), location=loc, **kw)


def test_effective_sessions_and_supersede() -> None:
    """A correction replaces the original session."""
    original = _session(8, 0, 17, 0)
    ledger = Ledger(TZ, [original])
    assert ledger.summarize(DAY, SETTINGS).net_minutes == 540 - 30
    correction = _session(8, 30, 17, 0, source=Source.CORRECTION, supersedes=original.id)
    changed = ledger.add(correction)
    assert changed == {DAY}
    sessions = ledger.sessions(DAY)
    assert [s.id for s in sessions] == [correction.id]
    assert ledger.summarize(DAY, SETTINGS).net_minutes == 510 - 30
    # the original stays in the journal (audit trail)
    assert ledger.get(original.id) is original
    assert not ledger.is_effective(original.id)


def test_correction_moves_session_to_other_day() -> None:
    """Both days are reported as changed."""
    original = _session(8, 0, 12, 0)
    other_day = date(2026, 3, 3)
    ledger = Ledger(TZ, [original])
    moved = _session(8, 0, 12, 0, day=other_day, supersedes=original.id)
    assert ledger.add(moved) == {DAY, other_day}
    assert ledger.sessions(DAY) == []
    assert ledger.sessions(other_day) == [moved]


def test_void_removes_session() -> None:
    """A void entry removes a session from the projection."""
    session = _session(8, 0, 12, 0)
    ledger = Ledger(TZ, [session, VoidEntry(day=DAY, target=session.id)])
    assert ledger.sessions(DAY) == []
    assert ledger.summarize(DAY, SETTINGS).day_type == DayType.FREE


def test_day_type_priority_from_sessions() -> None:
    """Home office in the morning, office in the afternoon: office day."""
    ledger = Ledger(
        TZ,
        [
            _session(7, 30, 9, 0, Location.HOMEOFFICE),
            _session(10, 0, 16, 0, Location.OFFICE),
        ],
    )
    summary = ledger.summarize(DAY, SETTINGS)
    assert summary.day_type == DayType.OFFICE
    # the 60 min commute gap counts as break, no deduction
    assert summary.work.gap_minutes == 60
    assert summary.work.deduction_minutes == 0
    assert summary.net_minutes == 90 + 360


def test_manual_day_type_and_calendar_track() -> None:
    """User choice wins over the calendar; automatic falls back to the calendar."""
    ledger = Ledger(TZ, [DayTypeEntry(day=DAY, day_type=DayType.VACATION, source=Source.CALENDAR)])
    assert ledger.summarize(DAY, SETTINGS).day_type == DayType.VACATION
    ledger.add(DayTypeEntry(day=DAY, day_type=DayType.SICK, source=Source.SERVICE))
    assert ledger.summarize(DAY, SETTINGS).day_type == DayType.SICK
    # a later calendar refresh does not override the user's choice
    ledger.add(DayTypeEntry(day=DAY, day_type=DayType.VACATION, source=Source.CALENDAR))
    assert ledger.summarize(DAY, SETTINGS).day_type == DayType.SICK
    # back to automatic -> calendar applies again
    ledger.add(DayTypeEntry(day=DAY, day_type=None, source=Source.SERVICE))
    assert ledger.summarize(DAY, SETTINGS).day_type == DayType.VACATION


def test_sessions_override_vacation() -> None:
    """Work on a vacation day: work day with hint."""
    ledger = Ledger(
        TZ,
        [
            DayTypeEntry(day=DAY, day_type=DayType.VACATION, source=Source.SERVICE),
            _session(9, 0, 11, 0),
        ],
    )
    summary = ledger.summarize(DAY, SETTINGS)
    assert summary.day_type == DayType.HOMEOFFICE
    assert summary.overridden_day_type == DayType.VACATION


def test_manual_breaks() -> None:
    """Manual breaks are rounded up to the full break."""
    brk = BreakEntry(day=DAY, minutes=15)
    ledger = Ledger(TZ, [_session(8, 0, 16, 45), brk])
    assert ledger.summarize(DAY, SETTINGS).net_minutes == 495
    ledger.add(VoidEntry(day=DAY, target=brk.id))
    assert ledger.summarize(DAY, SETTINGS).net_minutes == 525 - 30


def test_open_session_counts_until_now() -> None:
    """The running session is part of today's summary."""
    ledger = Ledger(TZ, [_session(7, 0, 9, 0)])
    open_session = OpenSession(start=_at(9, 30), location=Location.OFFICE, source=Source.ZONE)
    summary = ledger.summarize(DAY, SETTINGS, open_session, now=_at(12, 0))
    assert summary.work.gross_minutes == 120 + 150
    assert summary.day_type == DayType.OFFICE
    assert summary.open_since == open_session.start
    # without the open session the cached closed view is returned
    assert ledger.summarize(DAY, SETTINGS).work.gross_minutes == 120


def test_open_session_from_previous_day_is_clipped() -> None:
    """Only the part of an open session within the day counts."""
    ledger = Ledger(TZ)
    open_session = OpenSession(
        start=_at(22, 0, date(2026, 3, 1)), location=Location.HOMEOFFICE, source=Source.UI
    )
    summary = ledger.summarize(DAY, SETTINGS, open_session, now=_at(1, 0))
    assert summary.work.gross_minutes == 60


def test_company_car_flags() -> None:
    """Explicit flag > car tracker > default."""
    ledger = Ledger(TZ, [_session(8, 0, 16, 0, Location.OFFICE)])
    summary = ledger.summarize(DAY, SETTINGS)
    assert (summary.company_car_used, summary.company_car_reason) == (True, CAR_REASON_DEFAULT)

    ledger.add(CarEventEntry(day=DAY, event=CarEvent.ARRIVE, at=_at(7, 52)))
    ledger.add(CarEventEntry(day=DAY, event=CarEvent.LEAVE, at=_at(16, 8)))
    summary = ledger.summarize(DAY, SETTINGS)
    assert summary.company_car_reason == CAR_REASON_TRACKER
    assert summary.car_arrival == _at(7, 52)
    assert summary.car_departure == _at(16, 8)

    ledger.add(DayFlagEntry(day=DAY, company_car_used=False, source=Source.EVENING))
    summary = ledger.summarize(DAY, SETTINGS)
    assert (summary.company_car_used, summary.company_car_reason) == (False, CAR_REASON_MANUAL)
    assert not summary.company_car_trip


def test_company_car_only_on_office_days() -> None:
    """Home office days never count as company car trips."""
    ledger = Ledger(
        TZ,
        [_session(8, 0, 16, 0), DayFlagEntry(day=DAY, company_car_used=True)],
    )
    summary = ledger.summarize(DAY, SETTINGS)
    assert summary.company_car_used is None
    assert not summary.company_car_trip


def test_odometer_values() -> None:
    """First and last odometer reading of the day."""
    ledger = Ledger(
        TZ,
        [
            OdometerEntry(day=DAY, at=_at(17), value_km=12050.0),
            OdometerEntry(day=DAY, at=_at(7), value_km=12000.0),
        ],
    )
    summary = ledger.summarize(DAY, SETTINGS)
    assert (summary.odometer_start, summary.odometer_end) == (12000.0, 12050.0)


def _weekday(day: date) -> bool:
    """Monday to Friday."""
    return day.weekday() < 5


def test_year_counts() -> None:
    """Counters for the tax evaluation."""
    d2, d3, d4, d5, d6 = (date(2026, 3, n) for n in (2, 3, 4, 5, 6))
    ledger = Ledger(
        TZ,
        [
            _session(8, 0, 16, 0, Location.OFFICE, day=d2),
            _session(8, 0, 16, 0, Location.OFFICE, day=d3),
            DayFlagEntry(day=d3, company_car_used=False),  # by bike
            _session(8, 0, 16, 0, Location.HOMEOFFICE, day=d4),
            _session(8, 0, 16, 0, Location.BUSINESS_TRIP, day=d5),
            DayTypeEntry(day=d6, day_type=DayType.VACATION),
            _session(8, 0, 16, 0, Location.HOMEOFFICE, day=date(2025, 12, 30)),
        ],
    )
    counts = ledger.year_counts(2026, SETTINGS, _weekday)
    assert counts.office_days == 2
    assert counts.company_car_trips == 1
    assert counts.home_office_days == 1
    assert counts.business_trip_days == 1
    assert counts.vacation_days == 1
    assert ledger.year_counts(2026, SETTINGS, _weekday, until=d3).office_days == 2
    assert ledger.year_counts(2026, SETTINGS, _weekday, until=d2).office_days == 1
    assert ledger.year_counts(2025, SETTINGS, _weekday).home_office_days == 1


def test_vacation_days_are_workdays() -> None:
    """Weekends and holidays take no vacation day, sick days are calendar days."""
    days = [date(2026, 4, n) for n in range(2, 9)]  # Thursday to Wednesday with Easter
    entries: list[JournalEntry] = [DayTypeEntry(day=d, day_type=DayType.VACATION) for d in days]

    def scheduled(day: date) -> bool:
        return _weekday(day) and day.day not in (3, 6)

    assert Ledger(TZ, entries).year_counts(2026, SETTINGS, scheduled).vacation_days == 3
    # a closed day keeps the workdays of that time: Tuesday was no workday then
    entries += [
        DayClosingEntry(day=days[0], day_type=DayType.VACATION, scheduled_workday=True),
        DayClosingEntry(day=days[5], day_type=DayType.VACATION, scheduled_workday=False),
    ]
    assert Ledger(TZ, entries).year_counts(2026, SETTINGS, scheduled).vacation_days == 2
    assert Ledger(TZ, entries).year_counts(2026, SETTINGS, lambda _: False).vacation_days == 1

    sick = [DayTypeEntry(day=d, day_type=DayType.SICK) for d in days]
    assert Ledger(TZ, sick).year_counts(2026, SETTINGS, scheduled).sick_days == 7


def test_year_counts_include_open_session_today() -> None:
    """Today counts as soon as a session is running."""
    ledger = Ledger(TZ)
    open_session = OpenSession(start=_at(8), location=Location.HOMEOFFICE, source=Source.LAPTOP)
    counts = ledger.year_counts(2026, SETTINGS, _weekday, open_session=open_session, now=_at(9))
    assert counts.home_office_days == 1


def test_target_for_day() -> None:
    """Vacation and sick days are neutral, a free workday keeps the target."""
    assert target_for_day(DayType.HOMEOFFICE, True, 480) == 480
    assert target_for_day(DayType.VACATION, True, 480) == 0
    assert target_for_day(DayType.SICK, True, 480) == 0
    assert target_for_day(DayType.FREE, True, 480) == 480
    assert target_for_day(DayType.OFFICE, False, 480) == 0  # weekend or holiday


def test_closings_and_saldo() -> None:
    """The latest closing revision counts for the balance."""
    d2, d3 = date(2026, 3, 2), date(2026, 3, 3)
    ledger = Ledger(
        TZ,
        [
            DayClosingEntry(day=d2, revision=1, net_minutes=500, target_minutes=480),
            DayClosingEntry(day=d2, revision=2, net_minutes=450, target_minutes=480),
            DayClosingEntry(day=d3, revision=1, net_minutes=540, target_minutes=480),
        ],
    )
    assert ledger.closing(d2).revision == 2
    assert ledger.closed_saldo(d2, d3) == -30 + 60
    assert [c.day for c in ledger.closed_days(d2, date(2026, 3, 5))] == [d2, d3]
