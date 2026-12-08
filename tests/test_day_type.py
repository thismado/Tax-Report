"""Tests for the day type priority."""

from __future__ import annotations

from custom_components.arbeitszeit_steuer.const import DayType, Location
from custom_components.arbeitszeit_steuer.logic.day_type import resolve_day_type


def test_no_sessions_no_manual_is_free() -> None:
    """Without anything the day is free."""
    assert resolve_day_type([], None).day_type == DayType.FREE


def test_office_beats_home_office() -> None:
    """Office > home office."""
    result = resolve_day_type([Location.HOMEOFFICE, Location.OFFICE], None)
    assert result.day_type == DayType.OFFICE
    assert result.overridden is None


def test_office_beats_business_trip_beats_home_office() -> None:
    """Office > business trip > home office."""
    assert (
        resolve_day_type([Location.BUSINESS_TRIP, Location.OFFICE], None).day_type == DayType.OFFICE
    )
    assert (
        resolve_day_type([Location.HOMEOFFICE, Location.BUSINESS_TRIP], None).day_type
        == DayType.BUSINESS_TRIP
    )


def test_manual_work_type_takes_part_in_priority() -> None:
    """A manual office day stays office even with home office sessions."""
    assert resolve_day_type([Location.HOMEOFFICE], DayType.OFFICE).day_type == DayType.OFFICE
    # ... but cannot lower the priority of a session
    assert resolve_day_type([Location.OFFICE], DayType.HOMEOFFICE).day_type == DayType.OFFICE


def test_manual_work_type_without_sessions() -> None:
    """A manual work type applies without sessions (e.g. forgotten stamps)."""
    assert resolve_day_type([], DayType.HOMEOFFICE).day_type == DayType.HOMEOFFICE


def test_absence_without_sessions() -> None:
    """Vacation/sick/free apply when nothing was worked."""
    for absence in (DayType.VACATION, DayType.SICK, DayType.FREE):
        result = resolve_day_type([], absence)
        assert result.day_type == absence
        assert result.overridden is None


def test_sessions_override_absence() -> None:
    """Work on a vacation day makes it a work day and reports the override."""
    result = resolve_day_type([Location.HOMEOFFICE], DayType.VACATION)
    assert result.day_type == DayType.HOMEOFFICE
    assert result.overridden == DayType.VACATION


def test_generator_input() -> None:
    """Locations may be passed as a generator."""
    result = resolve_day_type((loc for loc in [Location.OFFICE]), DayType.SICK)
    assert result.day_type == DayType.OFFICE
    assert result.overridden == DayType.SICK
