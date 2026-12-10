"""Tests for the working day detection with holiday and absence calendars."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from custom_components.arbeitszeit_steuer.const import (
    CONF_ABSENCE_CALENDARS,
    CONF_HOLIDAY_CALENDAR,
    CONF_WORKDAY_ENTITY,
    DayType,
    Source,
)

from .conftest import SetupIntegration

EVENTS: dict[str, list[dict[str, Any]]] = {
    "calendar.feiertage": [
        {"start": "2026-04-03", "end": "2026-04-04", "summary": "Karfreitag"},
        {"start": "2026-04-06", "end": "2026-04-07", "summary": "Ostermontag"},
    ],
    "calendar.privat": [
        {"start": "2026-03-09", "end": "2026-03-14", "summary": "Urlaub Ostsee"},
        {
            "start": "2026-03-16T00:00:00+01:00",
            "end": "2026-03-17T00:00:00+01:00",
            "summary": "krank",
        },
        {"start": "2026-03-18", "end": "2026-03-19", "summary": "Zahnarzt"},
        {"start": "2026-03-19", "end": "2026-03-20", "summary": "Gleittag frei"},
    ],
}


def _register_calendar(hass: HomeAssistant) -> list[ServiceCall]:
    calls: list[ServiceCall] = []

    async def _get_events(call: ServiceCall) -> dict[str, Any]:
        calls.append(call)
        ids = call.data["entity_id"]
        ids = [ids] if isinstance(ids, str) else ids
        return {eid: {"events": EVENTS.get(eid, [])} for eid in ids}

    hass.services.async_register(
        "calendar", "get_events", _get_events, supports_response=SupportsResponse.ONLY
    )
    return calls


CAL_OPTIONS = {
    CONF_HOLIDAY_CALENDAR: "calendar.feiertage",
    CONF_ABSENCE_CALENDARS: ["calendar.privat"],
}


async def test_holiday_today(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """A holiday makes the day free and removes the target."""
    _register_calendar(hass)
    entry = await setup_integration(at="2026-04-06T08:00:00+02:00", **CAL_OPTIONS)
    data = entry.runtime_data.data
    assert data.status.holiday == "Ostermontag"
    assert not data.status.scheduled
    assert not data.status.is_workday
    assert data.status.reason == "holiday"
    assert data.target_minutes == 0


async def test_vacation_from_calendar(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """A multi-day all-day vacation entry marks each day."""
    _register_calendar(hass)
    entry = await setup_integration(at="2026-03-10T08:00:00+01:00", **CAL_OPTIONS)
    coordinator = entry.runtime_data
    status = coordinator.data.status
    assert status.absence == DayType.VACATION
    assert status.scheduled
    assert not status.is_workday
    assert status.reason == "vacation"
    assert coordinator.data.today.day_type == DayType.VACATION
    assert coordinator.data.target_minutes == 0
    cal = coordinator.ledger.calendar_entry(date(2026, 3, 10))
    assert cal.source == Source.CALENDAR

    # the user overrides the calendar
    await coordinator.async_set_day_type(date(2026, 3, 10), DayType.HOMEOFFICE)
    assert coordinator.workday.status(date(2026, 3, 10)).is_workday


async def test_calendar_range(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Holidays and absences over a range (used for catch-up and import)."""
    _register_calendar(hass)
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **CAL_OPTIONS)
    info = await entry.runtime_data.workday.async_calendar_info(date(2026, 3, 13), date(2026, 4, 6))
    assert info[date(2026, 3, 13)] == (None, DayType.VACATION)
    assert info[date(2026, 3, 14)] == (None, None)
    assert info[date(2026, 3, 16)] == (None, DayType.SICK)
    assert info[date(2026, 3, 17)] == (None, None)  # timed event ends at midnight
    assert info[date(2026, 3, 18)] == (None, None)  # no keyword
    assert info[date(2026, 3, 19)] == (None, DayType.FREE)
    assert info[date(2026, 4, 3)] == ("Karfreitag", None)


async def test_calendar_entry_only_written_on_change(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Repeated refreshes do not write duplicate entries."""
    calls = _register_calendar(hass)
    entry = await setup_integration(at="2026-03-10T08:00:00+01:00", **CAL_OPTIONS)
    coordinator = entry.runtime_data
    before = len(coordinator.ledger.entries_for_day(date(2026, 3, 10)))
    await coordinator.workday.async_record(date(2026, 3, 10), date(2026, 3, 10))
    assert len(coordinator.ledger.entries_for_day(date(2026, 3, 10))) == before
    assert len(calls) >= 2


async def test_weekend_and_workday_entity(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Weekends are no workdays; the optional workday entity can veto."""
    entry = await setup_integration(at="2026-03-07T10:00:00+01:00")
    status = entry.runtime_data.data.status
    assert not status.weekday
    assert status.reason == "not_a_workday"
    await hass.config_entries.async_unload(entry.entry_id)

    hass.states.async_set("binary_sensor.workday", "off")
    entry = await setup_integration(
        at="2026-03-09T10:00:00+01:00", **{CONF_WORKDAY_ENTITY: "binary_sensor.workday"}
    )
    status = entry.runtime_data.data.status
    assert status.weekday
    assert status.workday_entity is False
    assert not status.is_workday
    assert status.reason == "workday_entity"


async def test_calendar_error_changes_nothing(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Without a working calendar service nothing is recorded."""
    entry = await setup_integration(at="2026-03-10T08:00:00+01:00", **CAL_OPTIONS)
    coordinator = entry.runtime_data
    assert coordinator.ledger.calendar_entry(date(2026, 3, 10)) is None
    assert coordinator.data.status.is_workday
