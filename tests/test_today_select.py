"""Tests for the select "Heute": one choice for location, absence and stop."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.arbeitszeit_steuer.companion import status_info, today_mode
from custom_components.arbeitszeit_steuer.const import (
    DOMAIN,
    TODAY_MODES,
    DayType,
    Location,
    Source,
)
from custom_components.arbeitszeit_steuer.models import DayTypeEntry

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")
ENTITY = "select.arbeitszeit_heute"
MONDAY = date(2026, 3, 2)


async def _choose(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        "select", "select_option", {"entity_id": ENTITY, "option": option}, blocking=True
    )
    await hass.async_block_till_done()


def _state(hass: HomeAssistant) -> str:
    return hass.states.get(ENTITY).state


async def test_locations_and_stop(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """A location starts or switches the session, "off" stops it."""
    hass.config.language = "de"
    entry = await setup_integration()
    coordinator = entry.runtime_data
    state = hass.states.get(ENTITY)
    assert state.attributes["options"] == list(TODAY_MODES)
    assert state.state == "off"

    await _choose(hass, "office")
    assert coordinator.open_session.location == Location.OFFICE
    assert coordinator.open_session.source == Source.UI
    assert _state(hass) == "office"
    # the same location again changes nothing
    started = coordinator.open_session.start
    await _choose(hass, "office")
    assert coordinator.open_session.start == started

    freezer.move_to(datetime(2026, 3, 2, 10, 0, tzinfo=TZ))
    await _choose(hass, "homeoffice")
    assert coordinator.open_session.location == Location.HOMEOFFICE
    assert coordinator.preferred_location == Location.HOMEOFFICE
    # the office part is closed, the running part is counted
    assert [s.location for s in coordinator.data.today.sessions] == [
        Location.OFFICE,
        Location.HOMEOFFICE,
    ]

    freezer.move_to(datetime(2026, 3, 2, 12, 0, tzinfo=TZ))
    await _choose(hass, "off")
    assert coordinator.open_session is None
    assert _state(hass) == "off"
    # nothing running: no error, nothing changes
    await _choose(hass, "off")
    assert coordinator.ledger.user_day_type(MONDAY) is None
    assert coordinator.data.today.day_type == DayType.OFFICE


async def test_absence_and_back_to_work(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Vacation stops the session and sets the day; a location resets it."""
    hass.config.language = "de"
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await _choose(hass, "office")

    freezer.move_to(datetime(2026, 3, 2, 9, 0, tzinfo=TZ))
    await _choose(hass, "vacation")
    assert coordinator.open_session is None
    assert coordinator.ledger.user_day_type(MONDAY) == DayType.VACATION
    assert _state(hass) == "vacation"
    assert status_info(coordinator.data, "de")["modus"] == "vacation"
    # the hour in the office still counts: the vacation is shown as overridden
    assert coordinator.data.today.day_type == DayType.OFFICE
    assert coordinator.data.today.overridden_day_type == DayType.VACATION

    freezer.move_to(datetime(2026, 3, 2, 10, 0, tzinfo=TZ))
    await _choose(hass, "homeoffice")
    assert coordinator.ledger.user_day_type(MONDAY) is None
    assert coordinator.open_session.location == Location.HOMEOFFICE
    assert coordinator.data.today.overridden_day_type is None

    for option, day_type in (("sick", DayType.SICK), ("free", DayType.FREE)):
        await _choose(hass, option)
        assert coordinator.ledger.user_day_type(MONDAY) == day_type
        assert _state(hass) == option
    assert coordinator.open_session is None


async def test_work_type_correction_stays(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """A day corrected to a work type keeps the correction when work starts."""
    hass.config.language = "de"
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await coordinator.async_set_day_type(MONDAY, DayType.BUSINESS_TRIP)
    await _choose(hass, "office")
    assert coordinator.ledger.user_day_type(MONDAY) == DayType.BUSINESS_TRIP
    assert _state(hass) == "office"


async def test_calendar_holiday_and_days_off(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Calendar absences, public holidays and weekends."""
    hass.config.language = "de"
    entry = await setup_integration()
    coordinator = entry.runtime_data

    async def _refresh(at: datetime) -> None:
        freezer.move_to(at)
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    calendar = [
        DayTypeEntry(day=date(2026, 3, 3), day_type=DayType.SICK, source=Source.CALENDAR),
        DayTypeEntry(day=date(2026, 3, 4), holiday="Testfeiertag", source=Source.CALENDAR),
    ]
    await coordinator.async_append(calendar)
    await _refresh(datetime(2026, 3, 3, 9, 0, tzinfo=TZ))
    assert today_mode(coordinator.data) == "sick"
    assert _state(hass) == "sick"
    await _refresh(datetime(2026, 3, 4, 9, 0, tzinfo=TZ))
    assert _state(hass) == "free"
    await _refresh(datetime(2026, 3, 7, 9, 0, tzinfo=TZ))  # Saturday
    assert _state(hass) == "free"
    # working on a Saturday shows the location
    await _choose(hass, "homeoffice")
    assert _state(hass) == "homeoffice"
    freezer.move_to(datetime(2026, 3, 7, 11, 0, tzinfo=TZ))
    await _choose(hass, "off")
    assert _state(hass) == "free"
    await _refresh(datetime(2026, 3, 9, 9, 0, tzinfo=TZ))  # Monday, not clocked in
    assert _state(hass) == "off"


async def test_english_entity_id(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """The ID named in the docs for English installations."""
    hass.config.language = "en"
    await setup_integration()
    entity_id = "select.working_time_today"
    assert hass.states.get(entity_id).state == "off"
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.runtime_data.open_session is None
