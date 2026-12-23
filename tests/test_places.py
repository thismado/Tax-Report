"""Tests for the places of business trips, the three-month limit and its warning."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)
import voluptuous as vol

from custom_components.arbeitszeit_steuer.assistant import trip_texts
from custom_components.arbeitszeit_steuer.const import (
    CONF_CAR_ADDRESS_SENSOR,
    CONF_CAR_TRACKER,
    CONF_NOTIFY_SERVICE,
    CONF_TRIP_BREAKFAST,
    DOMAIN,
    Location,
    Source,
)
from custom_components.arbeitszeit_steuer.coordinator import ArbeitszeitCoordinator
from custom_components.arbeitszeit_steuer.export import trip_rows
from custom_components.arbeitszeit_steuer.models import OpenTrip, TripEntry, entry_from_dict

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")
PERSON = "person.mado"
ADDRESS = "sensor.auto_adresse"
CAR = "device_tracker.auto"
NOTIFY = {CONF_NOTIFY_SERVICE: "notify.mobile_app_iphone"}
SENSORS = {CONF_CAR_ADDRESS_SENSOR: ADDRESS, CONF_CAR_TRACKER: CAR}

HOME = "Heimweg 1, 30159 Hannover, Deutschland"
SITE_A = "Musterstraße 5, 20095 Hamburg, Deutschland"
SITE_B = "Hafenweg 12, 20457 Hamburg, Deutschland"
HOTEL = "Am Kai 3, 21073 Buxtehude, Deutschland"
BREMEN = "Marktplatz 1, 28195 Bremen, Deutschland"


def _at(day: int, hour: int, minute: int = 0, month: int = 3) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=TZ)


@pytest.fixture
def notes(hass: HomeAssistant) -> list[ServiceCall]:
    """Notifications sent to the phone."""
    return async_mock_service(hass, "notify", "mobile_app_iphone")


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: datetime) -> None:
    freezer.move_to(to)
    async_fire_time_changed(hass, to)
    await hass.async_block_till_done()


async def _car(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    at: datetime,
    address: str | None,
    tracker: str = "not_home",
) -> None:
    """The car parks at ``address`` (``None``: it starts driving, the address stays)."""
    freezer.move_to(at)
    hass.states.async_set(CAR, "unknown" if address is None else tracker)
    if address is not None:
        hass.states.async_set(ADDRESS, address)
    await _tick(hass, freezer, at + timedelta(minutes=1))


async def _trip(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN, "correct_trip", data, blocking=True, return_response=True
    )


async def _week(
    hass: HomeAssistant, monday: date, place: str = "Hamburg", days: int = 5, **data: Any
) -> dict[str, Any]:
    """A trip from Monday to Friday (``days`` working days)."""
    last = monday + timedelta(days=days - 1)
    return await _trip(
        hass, abfahrt=f"{monday} 07:00", rueckkehr=f"{last} 18:00", orte=place, **data
    )


async def _weeks(hass: HomeAssistant, first: date, count: int, place: str = "Hamburg") -> None:
    for number in range(count):
        await _week(hass, first + timedelta(weeks=number), place)


def _texts(notes: list[ServiceCall], title: str) -> list[str]:
    return [c.data["message"] for c in notes if c.data.get("title", "").startswith(title)]


async def test_places_from_the_company_car(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    notes: list[ServiceCall],
) -> None:
    """Longest stay during the working time; not home, hotel or the road."""
    freezer.move_to(_at(1, 18))
    hass.states.async_set(PERSON, "home")
    hass.states.async_set(CAR, "home")
    hass.states.async_set(ADDRESS, HOME)
    entry = await setup_integration(at="2026-03-02T06:00:00+01:00", **NOTIFY, **SENSORS)
    coordinator: ArbeitszeitCoordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, source=Source.DASHBOARD)
    await hass.async_block_till_done()
    freezer.move_to(_at(2, 6, 30))
    hass.states.async_set(PERSON, "not_home")
    await hass.async_block_till_done()
    ((parked, address),) = coordinator.open_trip.stops
    assert (datetime.fromisoformat(parked), address) == (_at(1, 18), HOME)

    # five hours on the road, then four hours at the customer
    await _car(hass, freezer, _at(2, 6, 32), None)
    await _car(hass, freezer, _at(2, 11, 30), SITE_A)
    assert coordinator.open_trip_places(coordinator.open_trip) == (
        {"2026-03-02": "Hamburg"},
        {"2026-03-02": "Musterstraße 5"},
    )
    await _car(hass, freezer, _at(2, 15, 30), None)
    await _car(hass, freezer, _at(2, 16, 0), HOTEL)
    freezer.move_to(_at(2, 16, 30))
    await coordinator.async_stop(source=Source.UI)

    # second day: two addresses in Hamburg, longer in Bremen than at each of them
    await _tick(hass, freezer, _at(3, 8, 0))
    await coordinator.async_start(Location.BUSINESS_TRIP, source=Source.UI)
    await _car(hass, freezer, _at(3, 8, 10), SITE_A)
    await _car(hass, freezer, _at(3, 10, 10), BREMEN)
    await _car(hass, freezer, _at(3, 13, 10), SITE_B)
    # a cloud failure is no departure
    freezer.move_to(_at(3, 14, 0))
    hass.states.async_set(ADDRESS, "unavailable")
    hass.states.async_set(CAR, "unavailable")
    await _tick(hass, freezer, _at(3, 14, 10))
    await _car(hass, freezer, _at(3, 14, 30), SITE_B)
    assert [address for _, address in coordinator.open_trip.stops] == [
        HOME, "", SITE_A, "", HOTEL, SITE_A, BREMEN, SITE_B,
    ]  # fmt: skip
    freezer.move_to(_at(3, 17, 0))
    await coordinator.async_stop(source=Source.UI)

    # third day without work, back home
    await _car(hass, freezer, _at(4, 9, 0), BREMEN)
    freezer.move_to(_at(4, 12, 0))
    hass.states.async_set(PERSON, "home")
    await hass.async_block_till_done()
    (trip,) = coordinator.ledger.trips()
    assert trip.places == {"2026-03-02": "Hamburg", "2026-03-03": "Hamburg"}
    assert trip.streets == {"2026-03-02": "Musterstraße 5", "2026-03-03": "Hafenweg 12"}
    assert _texts(notes, "Dienstreise 02.–04.03. erfasst") == [
        "Mehrtägig in Hamburg, 06:30 bis 12:00. Pauschalen 14 € + 28 € + 14 €,"
        " Frühstück 2× 5,60 € = −11,20 €, zusammen 44,80 € (vom Arbeitgeber erstattet)."
        " Anpassen im Dashboard."
    ]


async def test_running_trip_survives_a_restart(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The addresses are stored; the same address after a restart is no new stop."""
    freezer.move_to(_at(2, 6))
    hass.states.async_set(PERSON, "not_home")
    hass.states.async_set(ADDRESS, HOME)
    entry = await setup_integration(
        at="2026-03-02T09:00:00+01:00", **{CONF_CAR_ADDRESS_SENSOR: ADDRESS}
    )
    await entry.runtime_data.async_start(Location.BUSINESS_TRIP, _at(2, 7), Source.UI)
    await hass.async_block_till_done()
    freezer.move_to(_at(2, 9, 30))
    hass.states.async_set(ADDRESS, SITE_A)
    await _tick(hass, freezer, _at(2, 9, 31))
    stops = entry.runtime_data.open_trip.stops
    assert [address for _, address in stops] == [HOME, SITE_A]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _tick(hass, freezer, _at(2, 11, 0))
    coordinator = entry.runtime_data
    assert coordinator.open_trip.stops == stops
    # the departure address does not count, even when it is reported again
    hass.states.async_set(ADDRESS, HOME)
    await _tick(hass, freezer, _at(2, 18, 0))
    assert coordinator.open_trip_places(coordinator.open_trip)[0] == {"2026-03-02": "Hamburg"}


async def test_place_not_found(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    notes: list[ServiceCall],
) -> None:
    """The car stayed at home (train): the notification says that the place is missing."""
    freezer.move_to(_at(1, 18))
    hass.states.async_set(PERSON, "not_home")
    hass.states.async_set(ADDRESS, HOME)
    entry = await setup_integration(
        at="2026-03-02T08:00:00+01:00", **NOTIFY, **{CONF_CAR_ADDRESS_SENSOR: ADDRESS}
    )
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, _at(2, 7), Source.UI)
    await hass.async_block_till_done()
    freezer.move_to(_at(2, 17, 30))
    hass.states.async_set(PERSON, "home")
    await hass.async_block_till_done()
    assert coordinator.ledger.trips()[0].places is None
    assert _texts(notes, "Dienstreise 02.03. erfasst") == [
        "Eintägig, 07:00 bis 17:30 (10,5 h). Pauschale 14,00 € (vom Arbeitgeber erstattet)."
        " Ort nicht erkannt. Anpassen im Dashboard."
    ]


async def test_edit_places(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Places for all days or single days; the street goes with another town."""
    entry = await setup_integration(at="2026-03-20T09:00:00+01:00")
    coordinator = entry.runtime_data
    response = await _trip(
        hass, abfahrt="2026-03-09 07:00", rueckkehr="2026-03-11 19:00", orte="  Hamburg "
    )
    trip = coordinator.ledger.get(response["reise_id"])
    days = ("2026-03-09", "2026-03-10", "2026-03-11")
    assert trip.places == dict.fromkeys(days, "Hamburg")
    trip.streets = dict.fromkeys(days, "Musterstraße 5")

    response = await _trip(
        hass,
        reise_id=trip.id,
        orte="2026-03-10=Hamburg – Kunde B, Halle 2, 2026-03-11=Bremen",
        ohne_dreimonatsfrist="ja",
    )
    trip = coordinator.ledger.get(response["reise_id"])
    assert trip.places == {
        "2026-03-09": "Hamburg",
        "2026-03-10": "Hamburg – Kunde B, Halle 2",
        "2026-03-11": "Bremen",
    }
    assert trip.streets == dict.fromkeys(days[:2], "Musterstraße 5")
    assert trip.unlimited
    assert coordinator.known_places() == ["Bremen", "Hamburg – Kunde B, Halle 2", "Hamburg"]

    # a shorter trip keeps the places of its days, other changes keep them, too
    response = await _trip(hass, reise_id=trip.id, rueckkehr="2026-03-10 19:00", notiz="Messe")
    trip = coordinator.ledger.get(response["reise_id"])
    assert set(trip.places) == {"2026-03-09", "2026-03-10"}
    assert trip.unlimited
    response = await _trip(hass, reise_id=trip.id, orte={"2026-03-09": ""})
    trip = coordinator.ledger.get(response["reise_id"])
    assert set(trip.places) == {"2026-03-10"}
    response = await _trip(hass, reise_id=trip.id, orte="", ohne_dreimonatsfrist=False)
    trip = coordinator.ledger.get(response["reise_id"])
    assert (trip.places, trip.streets, trip.unlimited) == (None, None, False)

    with pytest.raises(ServiceValidationError) as err:
        await _trip(hass, reise_id=trip.id, orte="2026-03-12=Hamburg")
    assert err.value.translation_key == "trip_place_invalid"
    assert err.value.translation_placeholders == {"day": "12.03.2026"}
    with pytest.raises(vol.Invalid):
        await _trip(hass, reise_id=trip.id, orte="x" * 101)


async def test_edit_places_of_the_running_trip(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The user's place wins over the car; it is kept on return."""
    freezer.move_to(_at(2, 6))
    hass.states.async_set(PERSON, "not_home")
    hass.states.async_set(ADDRESS, HOME)
    entry = await setup_integration(
        at="2026-03-02T09:00:00+01:00", **{CONF_CAR_ADDRESS_SENSOR: ADDRESS}
    )
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.BUSINESS_TRIP, _at(2, 7), Source.UI)
    await hass.async_block_till_done()
    freezer.move_to(_at(2, 9, 30))
    hass.states.async_set(ADDRESS, SITE_A)
    await _tick(hass, freezer, _at(2, 12, 0))
    trip_id = coordinator.open_trip.id
    await _trip(hass, reise_id=trip_id, orte="2026-03-02=Hamburg – Kunde A")
    with pytest.raises(ServiceValidationError):
        await _trip(hass, reise_id=trip_id, orte="2026-03-03=Hamburg")
    assert coordinator.open_trip.start == _at(2, 7)
    await coordinator.async_stop(source=Source.UI)
    await _tick(hass, freezer, _at(3, 8, 0))
    assert coordinator.open_trip.places == {"2026-03-02": "Hamburg – Kunde A"}
    response = await _trip(
        hass, reise_id=trip_id, rueckkehr="2026-03-03 08:30", orte={"2026-03-03": "Bremen"}
    )
    trip = coordinator.ledger.get(response["reise_id"])
    assert trip.places == {"2026-03-02": "Hamburg – Kunde A", "2026-03-03": "Bremen"}
    assert trip.streets == {"2026-03-02": "Musterstraße 5"}


async def test_no_allowance_after_three_months(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """March 2nd to June 1st; afterwards 0 €, unless exempt or another customer."""
    entry = await setup_integration(at="2026-06-13T09:00:00+02:00", **{CONF_TRIP_BREAKFAST: False})
    coordinator = entry.runtime_data
    await _weeks(hass, date(2026, 3, 2), 13)
    before = coordinator.data.tax_current.travel
    assert (before.days_partial, before.days_full, before.days_expired) == (26, 39, 0)

    last = await _week(hass, date(2026, 6, 1))
    travel = coordinator.data.tax_current.travel
    assert (travel.days_partial, travel.days_full, travel.days_expired) == (27, 39, 4)
    assert travel.net - before.net == Decimal("14.00")
    assert travel.reimbursed == travel.net

    (site,) = coordinator.data.sites
    assert (site.place, site.start, site.end) == ("Hamburg", date(2026, 3, 2), date(2026, 6, 1))
    trips = next(s for s in hass.states.async_all("sensor") if "dreimonatsfristen" in s.attributes)
    assert trips.attributes["dreimonatsfristen"] == [
        {
            "ort": "Hamburg",
            "beginn": "2026-03-02",
            "ende": "2026-06-01",
            "abgelaufen": True,
            "letzter_tag_vor_ort": "2026-06-05",
            "neubeginn_ab": "2026-07-04",
        }
    ]
    assert trips.attributes["tage_dreimonatsfrist_abgelaufen"] == 4

    # another customer in the same town has its own three months
    response = await _trip(hass, reise_id=last["reise_id"], orte="Hamburg – Kunde B")
    assert coordinator.data.tax_current.travel.days_expired == 0
    assert [s.place for s in coordinator.data.sites] == ["Hamburg", "Hamburg – Kunde B"]
    # exempt: the trip does not count at all
    response = await _trip(
        hass, reise_id=response["reise_id"], orte="Hamburg", ohne_dreimonatsfrist=True
    )
    assert coordinator.data.tax_current.travel.days_expired == 0
    assert coordinator.data.sites[0].last == date(2026, 5, 29)
    # corrections of an earlier trip change the period
    await _trip(hass, reise_id=response["reise_id"], ohne_dreimonatsfrist=False)
    assert coordinator.data.tax_current.travel.days_expired == 4
    first = coordinator.ledger.trips()[0]
    await _trip(hass, reise_id=first.id, orte="Bremen")
    assert coordinator.data.sites[-1].end == date(2026, 6, 8)
    assert coordinator.data.tax_current.travel.days_expired == 0


async def test_warning_two_weeks_before(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    notes: list[ServiceCall],
) -> None:
    """One notification per period, at 9 in the morning."""
    entry = await setup_integration(at="2026-05-16T12:00:00+02:00", **NOTIFY)
    coordinator = entry.runtime_data
    await _weeks(hass, date(2026, 3, 2), 11)
    # ends on June 1st: 15 days before it is too early
    await _tick(hass, freezer, _at(17, 9, month=5))
    title = "Hamburg: Dreimonatsfrist endet am 01.06."
    assert _texts(notes, title) == []
    await _tick(hass, freezer, _at(18, 8, 59, month=5))
    assert _texts(notes, title) == []
    await _tick(hass, freezer, _at(18, 9, month=5))
    assert _texts(notes, title) == ["Danach gibt es keine Verpflegungspauschale mehr."]
    await _tick(hass, freezer, _at(19, 9, month=5))
    assert len(_texts(notes, title)) == 1
    assert await hass.config_entries.async_reload(entry.entry_id)
    await _tick(hass, freezer, _at(20, 9, month=5))
    assert len(_texts(notes, title)) == 1

    # a correction moves the end: that is a new date to know
    coordinator = entry.runtime_data
    trips = coordinator.ledger.trips()
    await _trip(hass, reise_id=trips[0].id, orte="Bremen")
    trips = coordinator.ledger.trips()
    trips[1].streets = {"2026-03-09": "Musterstraße 5", "2026-03-10": "Hafenweg 12"}
    await _tick(hass, freezer, _at(26, 9, month=5))
    assert _texts(notes, "Hamburg: Dreimonatsfrist endet am 08.06.") == [
        "Danach gibt es keine Verpflegungspauschale mehr. Besucht: Musterstraße, Hafenweg."
        " Verschiedene Kunden? Dann im Dashboard trennen."
    ]
    # Bremen: one week in March, no longer visited
    assert _texts(notes, "Bremen") == []


async def test_no_warning_after_a_long_absence(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    notes: list[ServiceCall],
) -> None:
    """Four weeks without a visit: the period would begin anew anyway."""
    await setup_integration(at="2026-05-10T12:00:00+02:00", **NOTIFY)
    await _weeks(hass, date(2026, 3, 2), 7)  # last visit on April 17th
    for day in range(16, 32):
        await _tick(hass, freezer, _at(day, 9, month=5))
    assert _texts(notes, "Hamburg") == []


async def test_warning_waits_for_a_notify_service(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await setup_integration(at="2026-05-17T12:00:00+02:00")
    await _weeks(hass, date(2026, 3, 2), 11)
    await _tick(hass, freezer, _at(20, 9, month=5))
    assert entry.runtime_data.storage.state["site_warnings"] == {}


async def test_expired_trip_in_export_and_notification(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    notes: list[ServiceCall],
) -> None:
    """The first day still counts, the next two do not."""
    hass.states.async_set(PERSON, "not_home")
    entry = await setup_integration(at="2026-06-01T08:00:00+02:00", **NOTIFY)
    coordinator = entry.runtime_data
    await _weeks(hass, date(2026, 3, 2), 13)
    await coordinator.async_start(Location.BUSINESS_TRIP, _at(1, 7, month=6), Source.UI)
    await hass.async_block_till_done()
    freezer.move_to(_at(3, 18, month=6))
    await _trip(hass, reise_id=coordinator.open_trip.id, orte="Hamburg")
    hass.states.async_set(PERSON, "home")
    await hass.async_block_till_done()
    assert _texts(notes, "Dienstreise 01.–03.06. erfasst") == [
        "Mehrtägig in Hamburg, 07:00 bis 18:00. Pauschale 14,00 € (vom Arbeitgeber erstattet)."
        " Dreimonatsfrist abgelaufen: 2 Tage ohne Pauschale. Anpassen im Dashboard."
    ]

    rows = trip_rows(coordinator, date(2026, 6, 1), date(2026, 6, 30))
    columns = [rows[0].index(name) for name in ("Datum", "Ort", "Pauschale (€)", "Dreimonatsfrist")]
    assert [[row[c] for c in columns] for row in rows[1:]] == [
        ["2026-06-01", "Hamburg", "14,00", ""],
        ["2026-06-02", "Hamburg", "0,00", "abgelaufen"],
        ["2026-06-03", "Hamburg", "0,00", "abgelaufen"],
    ]
    trip = coordinator.ledger.trips()[-1]
    result = coordinator.trip_result(trip, coordinator.site_periods())
    all_over = replace(result, days=result.days[1:])
    assert trip_texts(all_over, ["Hamburg", "Bremen", "Kiel"])[1] == (
        "Mehrtägig in Hamburg, Bremen und Kiel, 07:00 bis 18:00: Dreimonatsfrist abgelaufen,"
        " keine Verpflegungspauschale. Anpassen im Dashboard."
    )
    await _trip(hass, reise_id=trip.id, ohne_dreimonatsfrist=True)
    rows = trip_rows(coordinator, date(2026, 6, 1), date(2026, 6, 30))
    assert {row[columns[3]] for row in rows[1:]} == {"ausgenommen"}


def test_trips_of_older_versions() -> None:
    """Journal and state written before places existed still load."""
    trip = TripEntry(day=date(2026, 3, 2), start=_at(2, 7), end=_at(2, 18), source=Source.UI)
    data = trip.to_dict()
    for key in ("places", "streets", "unlimited"):
        del data[key]
    loaded = entry_from_dict(data)
    assert isinstance(loaded, TripEntry)
    assert (loaded.places, loaded.streets, loaded.unlimited) == (None, None, False)
    current = OpenTrip.from_dict({"id": "x", "start": _at(2, 7).isoformat(), "source": "ui"})
    assert (current.stops, current.places) == ([], {})
