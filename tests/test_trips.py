"""Tests for business trips: capture, correction service, day type and figures."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.arbeitszeit_steuer.const import (
    CONF_NOTIFY_SERVICE,
    CONF_TRIP_BREAKFAST,
    CONF_TRIP_CALENDAR,
    CONF_TRIP_REIMBURSEMENT,
    DOMAIN,
    DayType,
    Location,
    Source,
)
from custom_components.arbeitszeit_steuer.models import TripEntry, VoidEntry

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")
PERSON = "person.mado"
NOTIFY = {CONF_NOTIFY_SERVICE: "notify.mobile_app_iphone"}


def _at(day: int, hour: int, minute: int = 0, month: int = 3) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=TZ)


@pytest.fixture
def notes(hass: HomeAssistant) -> list[ServiceCall]:
    """Notifications sent to the phone."""
    return async_mock_service(hass, "notify", "mobile_app_iphone")


@pytest.fixture
def calendar(hass: HomeAssistant) -> None:
    """Calendar with a business trip entry on every day."""

    async def _events(call: ServiceCall) -> dict[str, Any]:
        return {
            "calendar.arbeit": {
                "events": [
                    {"start": "2026-03-01", "end": "2026-04-01", "summary": "Dienstreise Hamburg"}
                ]
            }
        }

    hass.services.async_register(
        "calendar", "get_events", _events, supports_response=SupportsResponse.ONLY
    )


async def _person(hass: HomeAssistant, freezer: FrozenDateTimeFactory, state: str, at: datetime):
    freezer.move_to(at)
    hass.states.async_set(PERSON, state)
    await hass.async_block_till_done()


async def _move(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: datetime) -> None:
    freezer.move_to(to)
    async_fire_time_changed(hass, to)
    await hass.async_block_till_done()


def _titles(notes: list[ServiceCall]) -> list[str]:
    return [c.data["title"] for c in notes if "title" in c.data]


async def _trip(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN, "correct_trip", data, blocking=True, return_response=True
    )


async def test_multi_day_trip_from_calendar(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    calendar: None,
    notes: list[ServiceCall],
) -> None:
    """Leave home → open trip; nights in the hotel; home → trip recorded."""
    hass.states.async_set(PERSON, "home")
    entry = await setup_integration(
        at="2026-03-02T06:00:00+01:00", **NOTIFY, **{CONF_TRIP_CALENDAR: "calendar.arbeit"}
    )
    coordinator = entry.runtime_data
    await _person(hass, freezer, "not_home", _at(2, 6, 45))
    assert coordinator.open_session.location == Location.BUSINESS_TRIP
    trip = coordinator.open_trip
    assert trip is not None
    assert trip.start == _at(2, 6, 45)
    assert trip.source == Source.BUSINESS_TRIP

    # clocked out in the hotel; the trip goes on over midnight
    freezer.move_to(_at(2, 18, 30))
    await coordinator.async_stop(source=Source.UI)
    await _move(hass, freezer, _at(3, 0, 1))
    assert coordinator.open_trip is not None
    day3 = coordinator.ledger.summarize(date(2026, 3, 3), coordinator.settings.day_settings)
    assert day3.day_type == DayType.BUSINESS_TRIP
    assert day3.trip_id == trip.id

    freezer.move_to(_at(3, 8, 0))
    await coordinator.async_start(Location.BUSINESS_TRIP, source=Source.UI)
    await _person(hass, freezer, "home", _at(4, 19, 10))
    assert coordinator.open_trip is None
    trips = coordinator.ledger.trips()
    assert len(trips) == 1
    recorded = trips[0]
    assert (recorded.start, recorded.end) == (_at(2, 6, 45), _at(4, 19, 10))
    assert recorded.day == date(2026, 3, 2)
    assert recorded.overnight is None and recorded.meals is None

    info = next(c.data for c in notes if c.data.get("title") == "Dienstreise 02.–04.03. erfasst")
    assert info["message"] == (
        "Mehrtägig, 06:45 bis 19:10. Pauschalen 14 € + 28 € + 14 €,"
        " Frühstück 2× 5,60 € = −11,20 €, zusammen 44,80 € (vom Arbeitgeber erstattet)."
        " Anpassen im Dashboard."
    )
    # the question about the working time comes last
    assert _titles(notes)[-1] == "Dienstreise beendet um 19:10?"

    travel = coordinator.data.tax_current.travel
    assert (travel.single_trips, travel.multi_day_trips) == (0, 1)
    assert (travel.days_partial, travel.days_full) == (2, 1)
    assert travel.net == Decimal("44.80")
    assert travel.deductible == 0


async def test_trip_started_at_home_begins_when_leaving(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    notes: list[ServiceCall],
) -> None:
    """Stamped at home (e.g. "Heute: Dienstreise"): the trip begins at the door."""
    hass.states.async_set(PERSON, "home")
    entry = await setup_integration(
        at="2026-03-02T06:30:00+01:00",
        **NOTIFY,
        **{CONF_TRIP_REIMBURSEMENT: "none"},
    )
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, source=Source.DASHBOARD)
    await hass.async_block_till_done()
    assert coordinator.open_trip is None

    await _person(hass, freezer, "not_home", _at(2, 7, 5))
    assert coordinator.open_trip.start == _at(2, 7, 5)
    assert coordinator.open_trip.source == Source.DASHBOARD

    await _person(hass, freezer, "home", _at(2, 17, 30))
    trip = coordinator.ledger.trips()[0]
    assert (trip.start, trip.end) == (_at(2, 7, 5), _at(2, 17, 30))
    info = next(c.data for c in notes if c.data.get("title") == "Dienstreise 02.03. erfasst")
    assert info["message"] == (
        "Eintägig, 07:05 bis 17:30 (10,4 h). Pauschale 14,00 € (absetzbar). Anpassen im Dashboard."
    )
    travel = coordinator.data.tax_current.travel
    assert (travel.single_trips, travel.deductible) == (1, Decimal("14.00"))


async def test_trip_ended_at_home_without_leaving(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A trip session stamped and stopped at home is no trip."""
    hass.states.async_set(PERSON, "home")
    entry = await setup_integration(at="2026-03-02T06:30:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, source=Source.DASHBOARD)
    await hass.async_block_till_done()
    freezer.move_to(_at(2, 7, 0))
    await coordinator.async_stop(source=Source.UI)
    await hass.async_block_till_done()
    await _person(hass, freezer, "not_home", _at(2, 7, 30))
    assert coordinator.open_trip is None
    assert coordinator.ledger.trips() == []


async def test_trip_after_office_starts_at_the_office(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Office in the morning, then off to the customer: departure is the office end."""
    hass.states.async_set(PERSON, "home")
    entry = await setup_integration(at="2026-03-02T06:30:00+01:00")
    coordinator = entry.runtime_data
    await _person(hass, freezer, "not_home", _at(2, 7, 0))
    await coordinator.async_start(Location.OFFICE, _at(2, 7, 40), Source.UI)
    freezer.move_to(_at(2, 11, 0))
    await coordinator.async_start(Location.BUSINESS_TRIP, source=Source.UI)
    await hass.async_block_till_done()
    assert coordinator.open_trip.start == _at(2, 11, 0)
    # the office keeps priority for the day type
    assert coordinator.data.today.day_type == DayType.OFFICE


async def test_open_trip_closed_after_restart(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Missed arrival: the open trip ends when the person came home."""
    hass.states.async_set(PERSON, "not_home")
    entry = await setup_integration(at="2026-03-02T09:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, _at(2, 8, 0), Source.UI)
    await hass.async_block_till_done()
    assert coordinator.open_trip.start == _at(2, 8, 0)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    freezer.move_to(_at(2, 18, 0))
    hass.states.async_set(PERSON, "home")
    freezer.move_to(_at(2, 20, 0))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert coordinator.open_trip is None
    trip = coordinator.ledger.trips()[0]
    assert (trip.start, trip.end) == (_at(2, 8, 0), _at(2, 18, 0))


async def test_correct_trip_service(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
) -> None:
    """Add, correct and delete trips; the journal keeps the originals."""
    entry = await setup_integration(at="2026-03-20T09:00:00+01:00", **{CONF_TRIP_BREAKFAST: False})
    coordinator = entry.runtime_data
    response = await _trip(
        hass,
        abfahrt="2026-03-09 07:00",
        rueckkehr="2026-03-11 19:00",
        notiz="Kunde Hamburg",
        mahlzeiten="2026-03-10=f, 2026-03-11=fm",
    )
    first = coordinator.ledger.get(response["reise_id"])
    assert isinstance(first, TripEntry)
    assert first.meals == {"2026-03-10": "f", "2026-03-11": "fm"}
    assert first.note == "Kunde Hamburg"
    assert first.source == Source.CORRECTION
    for day in (9, 10, 11):
        assert (
            coordinator.ledger.summarize(
                date(2026, 3, day), coordinator.settings.day_settings
            ).day_type
            == DayType.BUSINESS_TRIP
        )
    travel = coordinator.data.tax_current.travel
    # 14 + 28 + 14 - 5.60 - 14 (5.60 + 11.20 capped at the 14 of the last day)
    assert travel.net == Decimal("36.40")

    # one day shorter: the meals of the dropped day go
    response = await _trip(hass, reise_id=first.id, rueckkehr="2026-03-10 20:00", erstattet=10)
    second = coordinator.ledger.get(response["reise_id"])
    assert second.supersedes == first.id
    assert second.meals == {"2026-03-10": "f"}
    assert second.reimbursed == 10
    assert not coordinator.ledger.is_effective(first.id)
    assert (
        coordinator.ledger.summarize(date(2026, 3, 11), coordinator.settings.day_settings).day_type
        == DayType.FREE
    )
    travel = coordinator.data.tax_current.travel
    assert travel.net == Decimal("22.40")
    assert travel.deductible == Decimal("12.40")

    # overlap is refused
    with pytest.raises(ServiceValidationError) as err:
        await _trip(hass, abfahrt="2026-03-10 08:00", rueckkehr="2026-03-10 18:00")
    assert err.value.translation_key == "trip_overlap"
    with pytest.raises(ServiceValidationError) as err:
        await _trip(hass, abfahrt="2026-03-12 08:00", rueckkehr="2026-03-12 07:00")
    assert err.value.translation_key == "trip_end_before_start"
    with pytest.raises(ServiceValidationError) as err:
        await _trip(
            hass,
            abfahrt="2026-03-12 08:00",
            rueckkehr="2026-03-12 18:00",
            mahlzeiten="2026-03-13=f",
        )
    assert err.value.translation_key == "trip_meals_invalid"

    # one-day trip over midnight without overnight stay
    response = await _trip(
        hass, abfahrt="2026-03-12 14:00", rueckkehr="2026-03-13 02:00", uebernachtung="nein"
    )
    night = coordinator.ledger.get(response["reise_id"])
    assert night.overnight is False
    travel = coordinator.data.tax_current.travel
    assert (travel.single_trips, travel.multi_day_trips) == (1, 1)

    await _trip(hass, reise_id=second.id, loeschen=True)
    assert [t.id for t in coordinator.ledger.trips()] == [night.id]
    voids = [e for e in coordinator.storage.entries() if isinstance(e, VoidEntry)]
    assert voids[-1].target == second.id
    with pytest.raises(ServiceValidationError) as err:
        await _trip(hass, reise_id="unknown", loeschen=True)
    assert err.value.translation_key == "unknown_trip"


async def test_correct_open_trip(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The trip in progress: move the departure, end it, or discard it."""
    hass.states.async_set(PERSON, "not_home")
    entry = await setup_integration(at="2026-03-02T09:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, _at(2, 8, 0), Source.UI)
    await hass.async_block_till_done()
    trip_id = coordinator.open_trip.id

    await _trip(hass, reise_id=trip_id, abfahrt="2026-03-02 07:15")
    assert coordinator.open_trip.start == _at(2, 7, 15)
    with pytest.raises(ServiceValidationError) as err:
        await _trip(hass, reise_id=trip_id, notiz="x")
    assert err.value.translation_key == "trip_end_required"

    freezer.move_to(_at(2, 19, 0))
    response = await _trip(hass, reise_id=trip_id, rueckkehr="2026-03-02 18:45", notiz="Messe")
    assert coordinator.open_trip is None
    trip = coordinator.ledger.get(response["reise_id"])
    assert (trip.start, trip.end, trip.note) == (_at(2, 7, 15), _at(2, 18, 45), "Messe")

    await coordinator.async_trip_start(_at(2, 19, 30), Source.UI)
    await _trip(hass, reise_id=coordinator.open_trip.id, loeschen=True)
    assert coordinator.open_trip is None
    assert len(coordinator.ledger.trips()) == 1


async def test_previous_year_trip_figures(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
) -> None:
    """A trip over the turn of the year counts its days in each year."""
    entry = await setup_integration(at="2026-01-10T09:00:00+01:00")
    coordinator = entry.runtime_data
    await _trip(hass, abfahrt="2025-12-30 08:00", rueckkehr="2026-01-02 18:00")
    current = coordinator.data.tax_current.travel
    previous = coordinator.data.tax_previous.travel
    assert (previous.multi_day_trips, previous.days_partial, previous.days_full) == (1, 1, 1)
    assert (current.multi_day_trips, current.days_partial, current.days_full) == (0, 1, 1)
    assert (
        coordinator.ledger.summarize(date(2026, 1, 1), coordinator.settings.day_settings).day_type
        == DayType.BUSINESS_TRIP
    )
