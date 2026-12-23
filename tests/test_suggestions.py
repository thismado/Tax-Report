"""Tests for detectors, suggestions and notifications (flows of the sketch)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.arbeitszeit_steuer.const import (
    CONF_CAR_TRACKER,
    CONF_LAPTOP_ENTITY,
    CONF_NOTIFY_SERVICE,
    CONF_TRIP_CALENDAR,
    DOMAIN,
    DayType,
    Location,
    Source,
)
from custom_components.arbeitszeit_steuer.models import SuggestionKind, SuggestionStatus

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")
PERSON = "person.mado"
LAPTOP = "device_tracker.firmenlaptop"
CAR = "device_tracker.skoda"
OPTIONS = {
    CONF_NOTIFY_SERVICE: "notify.mobile_app_iphone",
    CONF_LAPTOP_ENTITY: LAPTOP,
    CONF_CAR_TRACKER: CAR,
}


def _at(hour: int, minute: int = 0, day: int = 2) -> datetime:
    return datetime(2026, 3, day, hour, minute, tzinfo=TZ)


class Phone:
    """Collects notifications and presses buttons."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[ServiceCall] = async_mock_service(hass, "notify", "mobile_app_iphone")

    @property
    def last(self) -> dict[str, Any]:
        return [c.data for c in self.calls if c.data.get("message") != "clear_notification"][-1]

    @property
    def titles(self) -> list[str]:
        return [c.data["title"] for c in self.calls if "title" in c.data]

    def buttons(self, data: dict[str, Any] | None = None) -> list[str]:
        data = data or self.last
        return [a["title"] for a in data["data"].get("actions", [])]

    def cleared(self) -> list[str]:
        return [
            c.data["data"]["tag"]
            for c in self.calls
            if c.data.get("message") == "clear_notification"
        ]

    async def press(self, title: str, reply: str | None = None) -> None:
        action = next(a for a in self.last["data"]["actions"] if a["title"] == title)
        payload = {"action": action["action"]}
        if reply is not None:
            payload["reply_text"] = reply
        self.hass.bus.async_fire("mobile_app_notification_action", payload)
        await self.hass.async_block_till_done()


@pytest.fixture
async def phone(hass: HomeAssistant) -> Phone:
    """Mock notify service of the companion app."""
    return Phone(hass)


@pytest.fixture
async def world(hass: HomeAssistant) -> None:
    """Person at home, laptop offline, office zone, car at home."""
    hass.states.async_set(PERSON, "home")
    hass.states.async_set(LAPTOP, "not_home")
    hass.states.async_set(CAR, "home")
    hass.states.async_set(
        "zone.buero",
        "0",
        {"friendly_name": "Büro", "latitude": 52.4, "longitude": 9.7, "radius": 150},
    )


async def _move(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: datetime) -> None:
    freezer.move_to(to)
    async_fire_time_changed(hass, to)
    await hass.async_block_till_done()


async def _laptop(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, state: str, at: datetime, wait: int
) -> None:
    freezer.move_to(at)
    hass.states.async_set(LAPTOP, state)
    await hass.async_block_till_done()
    await _move(hass, freezer, at + timedelta(minutes=wait, seconds=1))


async def test_laptop_start_adjust_and_confirm(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Flow 1 → 2 of the sketch: +5 min, then confirm."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    assert phone.last["title"] == "Homeoffice ab 08:12?"
    assert phone.last["message"] == "Laptop im Heimnetz online, du bist zu Hause."
    assert phone.buttons() == [
        "Bestätigen (08:12)",
        "−5 min",
        "+5 min",
        "Andere Zeit …",
        "Anderer Ort",
        "Ignorieren",
    ]
    assert phone.last["data"]["url"] == "/arbeitszeit-steuer/0"
    assert coordinator.data.open_suggestions == 1

    await phone.press("+5 min")
    assert phone.last["title"] == "Homeoffice ab 08:17?"
    assert phone.last["message"] == "Angepasst. Ereignis war: Laptop online um 08:12."
    await phone.press("Bestätigen (08:17)")
    assert coordinator.open_session.start == _at(8, 17)
    assert coordinator.open_session.source == Source.LAPTOP
    assert coordinator.data.open_suggestions == 0
    assert phone.cleared()


async def test_typed_time_and_invalid_input(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Flow 3 and 4: invalid input asks again, valid input stamps."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    await phone.press("Andere Zeit …", "8:75")
    assert phone.last["title"] == "„8:75“ ist keine Uhrzeit"
    assert (
        phone.last["message"] == "Bitte erneut eingeben. Der Vorschlag bleibt: Homeoffice ab 08:12."
    )
    assert phone.buttons() == ["Bestätigen (08:12)", "Andere Zeit …", "Ignorieren"]
    await phone.press("Andere Zeit …", "0805")
    assert entry.runtime_data.open_session.start == _at(8, 5)


async def test_other_location(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Flow 5: the time is kept, the location changes."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    await phone.press("Anderer Ort")
    assert phone.last["title"] == "Welcher Ort ab 08:12?"
    assert phone.buttons() == ["Homeoffice", "Büro", "Dienstreise", "Abbrechen"]
    await phone.press("Abbrechen")
    assert phone.last["title"] == "Homeoffice ab 08:12?"
    await phone.press("Anderer Ort")
    await phone.press("Büro")
    session = entry.runtime_data.open_session
    assert (session.location, session.start) == (Location.OFFICE, _at(8, 12))


async def test_ignore_suppresses_for_the_day(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """After "Ignorieren" the laptop does not suggest again today."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    await phone.press("Ignorieren")
    count = len(phone.titles)
    await _laptop(hass, freezer, "not_home", _at(9, 0), 10)
    await _laptop(hass, freezer, "home", _at(9, 30), 2)
    assert len(phone.titles) == count
    assert entry.runtime_data.open_suggestions() == []


async def test_no_suggestions_on_free_days(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Saturdays and vacation days get no suggestions."""
    entry = await setup_integration(at="2026-03-07T08:00:00+01:00", **OPTIONS)
    await _laptop(hass, freezer, "home", _at(8, 12, day=7), 2)
    assert phone.titles == []
    await _laptop(hass, freezer, "not_home", _at(9, 0, day=7), 10)
    await _move(hass, freezer, _at(8, 0, day=9))
    await entry.runtime_data.async_set_day_type(date(2026, 3, 9), DayType.VACATION)
    await _laptop(hass, freezer, "home", _at(8, 12, day=9), 2)
    assert phone.titles == []


async def test_laptop_offline_pause_and_finished(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Pause asks again when the laptop returns, Feierabend does not."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    await phone.press("Bestätigen (08:12)")

    await _laptop(hass, freezer, "not_home", _at(12, 31), 10)
    assert phone.last["title"] == "Pause oder Feierabend?"
    assert phone.last["message"] == "Laptop seit 12:31 offline."
    assert phone.buttons() == ["Pause", "Feierabend", "Andere Zeit …", "Ignorieren"]
    await phone.press("Pause")
    assert coordinator.open_session is None
    assert coordinator.ledger.sessions(date(2026, 3, 2))[-1].end == _at(12, 31)

    await _laptop(hass, freezer, "home", _at(13, 5), 2)
    assert phone.last["title"] == "Homeoffice ab 13:05?"
    await phone.press("Bestätigen (13:05)")

    await _laptop(hass, freezer, "not_home", _at(17, 0), 10)
    await phone.press("Andere Zeit …", "16:45")
    assert phone.last["title"] == "Ende 16:45: Pause oder Feierabend?"
    assert phone.buttons() == ["Pause", "Feierabend", "Abbrechen"]
    await phone.press("Feierabend")
    assert coordinator.ledger.sessions(date(2026, 3, 2))[-1].end == _at(16, 45)

    count = len(phone.titles)
    await _laptop(hass, freezer, "home", _at(19, 0), 2)
    assert len(phone.titles) == count


async def test_laptop_back_makes_stop_obsolete(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """An unanswered stop suggestion is dropped when the session ends otherwise."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE, _at(8, 0))
    await _laptop(hass, freezer, "home", _at(8, 1), 2)
    await _laptop(hass, freezer, "not_home", _at(12, 0), 10)
    assert len(coordinator.open_suggestions()) == 1
    await hass.services.async_call(DOMAIN, "stop", {"zeitpunkt": "12:00"}, blocking=True)
    await hass.async_block_till_done()
    assert coordinator.open_suggestions() == []
    assert any(s.status == SuggestionStatus.OBSOLETE for s in coordinator.suggestions())


async def test_location_change_without_buttons_away_then_home(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Away from home: no buttons; arriving home sends them again."""
    entry = await setup_integration(at="2026-03-02T07:10:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    hass.states.async_set(LAPTOP, "home")
    await hass.async_block_till_done()
    await coordinator.async_start(Location.HOMEOFFICE, source=Source.LAPTOP)
    await _laptop(hass, freezer, "not_home", _at(8, 50), 10)
    freezer.move_to(_at(9, 30))
    hass.states.async_set(PERSON, "Büro")
    await hass.async_block_till_done()
    data = [c.data for c in phone.calls if c.data.get("title", "").startswith("Wechsel")][-1]
    assert data["title"] == "Wechsel zu Büro ab 09:30?"
    assert data["message"].startswith(
        "Läuft: Homeoffice seit 07:10. Sie endet um 08:50 (Laptop offline)."
    )
    assert "actions" not in data["data"]
    assert "zu Hause kommt die Frage mit Buttons erneut" in data["message"]

    # answer from the dashboard
    response = await hass.services.async_call(
        DOMAIN, "respond_suggestion", {"antwort": "confirm"}, blocking=True, return_response=True
    )
    assert response["status"] == "confirmed"
    sessions = coordinator.ledger.sessions(date(2026, 3, 2))
    assert [(s.start, s.end) for s in sessions] == [(_at(7, 10), _at(8, 50))]
    assert coordinator.open_session.location == Location.OFFICE

    # leaving the office: suggestion without buttons, at home with buttons
    freezer.move_to(_at(16, 45))
    hass.states.async_set(PERSON, "not_home")
    await hass.async_block_till_done()
    assert phone.last["title"] == "Feierabend um 16:45?"
    assert "actions" not in phone.last["data"]
    freezer.move_to(_at(17, 20))
    hass.states.async_set(PERSON, "home")
    await hass.async_block_till_done()
    assert phone.last["title"] == "Feierabend um 16:45?"
    assert phone.buttons() == [
        "Bestätigen (16:45)",
        "−5 min",
        "+5 min",
        "Andere Zeit …",
        "Pause",
        "Ignorieren",
    ]
    await phone.press("Bestätigen (16:45)")
    assert coordinator.open_session is None


async def test_business_trip(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Calendar keyword: direct stamp when leaving, question when back."""

    async def _events(call: ServiceCall) -> dict[str, Any]:
        return {
            "calendar.arbeit": {
                "events": [
                    {"start": "2026-03-02", "end": "2026-03-03", "summary": "Dienstreise München"}
                ]
            }
        }

    hass.services.async_register(
        "calendar", "get_events", _events, supports_response=SupportsResponse.ONLY
    )
    entry = await setup_integration(
        at="2026-03-02T06:00:00+01:00", **OPTIONS, **{CONF_TRIP_CALENDAR: "calendar.arbeit"}
    )
    coordinator = entry.runtime_data
    freezer.move_to(_at(6, 45))
    hass.states.async_set(PERSON, "not_home")
    await hass.async_block_till_done()
    assert coordinator.open_session.location == Location.BUSINESS_TRIP
    assert coordinator.open_session.start == _at(6, 45)
    assert phone.last["title"] == "Dienstreise ab 06:45 gestempelt"
    assert "Dienstreise München" in phone.last["message"]

    freezer.move_to(_at(19, 20))
    hass.states.async_set(PERSON, "home")
    await hass.async_block_till_done()
    assert phone.last["title"] == "Dienstreise beendet um 19:20?"
    assert phone.last["message"] == "Home-Zone um 19:20 erreicht."
    assert phone.buttons()[-1] == "Ignorieren"
    await phone.press("−5 min")
    await phone.press("Bestätigen (19:15)")
    assert coordinator.open_session is None
    assert coordinator.data.today.day_type == DayType.BUSINESS_TRIP


async def test_apple_home_feedback_with_car_arrival(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Direct stamp via Apple Home with the company car's arrival time."""
    entry = await setup_integration(at="2026-03-02T07:40:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    freezer.move_to(_at(7, 52))
    hass.states.async_set(CAR, "Büro")
    await hass.async_block_till_done()
    assert coordinator.ledger.car_arrival(date(2026, 3, 2)) == _at(7, 52)

    freezer.move_to(_at(7, 58))
    await coordinator.async_apple_home(Location.OFFICE, True)
    await hass.async_block_till_done()
    assert phone.last["title"] == "Büro ab 07:58 gestempelt"
    assert "Dienstwagen angekommen um 07:52." in phone.last["message"]
    assert "actions" not in phone.last["data"]
    assert phone.last["data"]["url"] == "/arbeitszeit-steuer/0"

    freezer.move_to(_at(16, 50))
    hass.states.async_set(CAR, "not_home")
    await hass.async_block_till_done()
    freezer.move_to(_at(16, 52))
    await coordinator.async_apple_home(Location.OFFICE, False)
    await hass.async_block_till_done()
    assert phone.last["title"] == "Feierabend 16:52 gestempelt"
    assert "Dienstwagen im Büro: 07:52–16:50." in phone.last["message"]
    summary = coordinator.data.today
    assert summary.company_car_used is True
    assert summary.company_car_reason == "car_tracker"


async def test_reminder_after_30_minutes(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Unanswered suggestions are repeated once."""
    await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    await _move(hass, freezer, _at(8, 45))
    assert phone.last["title"] == "Erinnerung: Homeoffice ab 08:12?"
    assert "unbestätigt" in phone.last["message"]
    assert phone.buttons() == ["Bestätigen (08:12)", "Andere Zeit …", "Ignorieren"]


async def test_forgotten_and_evening(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """20:00 reminder with the last event, then the evening question."""
    entry = await setup_integration(at="2026-03-02T07:58:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.OFFICE, source=Source.APPLE_HOME)
    freezer.move_to(_at(12, 2))
    await coordinator.async_stop()
    freezer.move_to(_at(12, 40))
    await coordinator.async_start(Location.OFFICE)
    freezer.move_to(_at(16, 24))
    hass.states.async_set(PERSON, "Büro")
    await hass.async_block_till_done()
    hass.states.async_set(PERSON, "not_home")
    await hass.async_block_till_done()
    hass.states.async_set(PERSON, "home")
    await hass.async_block_till_done()
    # zone leave suggestion is ignored
    zone_stop = next(s for s in coordinator.open_suggestions() if s.kind == SuggestionKind.STOP)
    await hass.services.async_call(
        DOMAIN,
        "respond_suggestion",
        {"vorschlag_id": zone_stop.id, "antwort": "ignore"},
        blocking=True,
    )

    await _move(hass, freezer, _at(20, 0))
    assert phone.last["title"] == "Noch eingestempelt seit 12:40"
    assert phone.last["message"] == "Büro. Letztes Ereignis: Büro-Zone verlassen um 16:24."
    assert phone.buttons() == [
        "Feierabend um 16:24",
        "Andere Zeit …",
        "Jetzt beenden",
        "Ignorieren",
    ]
    await phone.press("Feierabend um 16:24")
    assert coordinator.open_session is None

    await _move(hass, freezer, _at(21, 0))
    assert phone.last["title"] == "Heute: Büro, 7,8 h – stimmt das?"
    assert phone.last["message"] == "07:58–12:02 und 12:40–16:24, mit Dienstwagen."
    assert phone.buttons() == ["Stimmt", "Ohne Dienstwagen (Rad)", "Zeiten korrigieren …"]
    await phone.press("Zeiten korrigieren …", "8-12, quatsch")
    assert phone.last["title"] == "„8-12, quatsch“ ist kein gültiger Zeitraum"
    await phone.press("Zeiten korrigieren …", "8:00-12:00, 12:30-16:45")
    sessions = coordinator.ledger.sessions(date(2026, 3, 2))
    assert [(s.start, s.end) for s in sessions] == [
        (_at(8, 0), _at(12, 0)),
        (_at(12, 30), _at(16, 45)),
    ]
    assert all(s.location == Location.OFFICE for s in sessions)


async def test_evening_without_company_car(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """ "Ohne Dienstwagen (Rad)" removes the trip from the 0.002 % count."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.OFFICE)
    freezer.move_to(_at(16, 0))
    await coordinator.async_stop()
    await _move(hass, freezer, _at(21, 0))
    await phone.press("Ohne Dienstwagen (Rad)")
    assert coordinator.data.tax_current.counts.office_days == 1
    assert coordinator.data.tax_current.counts.company_car_trips == 0


async def test_evening_time_changed_live(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """An evening time set by the time entity is used the same day."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(16, 0))
    await coordinator.async_stop()
    evening = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.unique_id.endswith("_evening_time")
    )
    await hass.services.async_call(
        "time", "set_value", {"entity_id": evening, "time": "18:30:00"}, blocking=True
    )
    await hass.async_block_till_done()
    await _move(hass, freezer, _at(18, 30))
    assert phone.last["title"] == "Heute: Homeoffice, 7,5 h – stimmt das?"
    calls = len(phone.calls)
    await _move(hass, freezer, _at(21, 0))
    assert len(phone.calls) == calls


async def test_unanswered_suggestions_are_logged_as_unconfirmed(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Open at 23:55: counted in the closing, expired after midnight."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    await _move(hass, freezer, _at(23, 55))
    assert coordinator.ledger.closing(date(2026, 3, 2)).unconfirmed_suggestions == 1
    await _move(hass, freezer, _at(0, 0, day=3) + timedelta(seconds=10))
    assert coordinator.open_suggestions() == []
    assert coordinator.suggestions()[0].status == SuggestionStatus.EXPIRED


async def test_override_hint(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """A session on a vacation day sends a hint without buttons."""
    entry = await setup_integration(at="2026-03-02T09:05:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await coordinator.async_set_day_type(date(2026, 3, 2), DayType.VACATION)
    await coordinator.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(11, 30))
    await coordinator.async_stop()
    await hass.async_block_till_done()
    assert phone.last["title"] == "Urlaubstag überschrieben"
    assert phone.last["message"] == (
        "Der 02.03. war als Urlaub eingetragen. Durch die Sitzung 09:05–11:30 "
        "zählt er jetzt als Homeoffice-Tag."
    )
    assert "actions" not in phone.last["data"]


async def test_respond_service_errors(
    hass: HomeAssistant, setup_integration: SetupIntegration, world: None, phone: Phone
) -> None:
    """Without an open suggestion the service fails."""
    from homeassistant.exceptions import ServiceValidationError

    await setup_integration(**OPTIONS)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "respond_suggestion", {"antwort": "confirm"}, blocking=True
        )


async def test_discard_makes_stop_suggestion_obsolete(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """Discarding the running session ends its open stop suggestion."""
    entry = await setup_integration(at="2026-03-02T07:58:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    session = await coordinator.async_start(Location.OFFICE, source=Source.APPLE_HOME)
    freezer.move_to(_at(9, 0))
    hass.states.async_set(PERSON, "Büro")
    await hass.async_block_till_done()
    hass.states.async_set(PERSON, "not_home")
    await hass.async_block_till_done()
    stop = next(s for s in coordinator.open_suggestions() if s.kind == SuggestionKind.STOP)
    await hass.services.async_call(
        DOMAIN, "correct_session", {"sitzung_id": session.id, "loeschen": True}, blocking=True
    )
    await hass.async_block_till_done()
    assert coordinator.open_session is None
    assert coordinator.assistant.get(stop.id).status == SuggestionStatus.OBSOLETE


async def test_card_answers_via_service(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    world: None,
    phone: Phone,
) -> None:
    """The sensor lists the buttons; the card answers them through the service."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", **OPTIONS)
    coordinator = entry.runtime_data
    await _laptop(hass, freezer, "home", _at(8, 12), 2)
    sensor = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_open_suggestions"
    )
    (item,) = hass.states.get(sensor).attributes["vorschlaege"]
    assert item["nachricht"]
    assert [(a["antwort"], a["titel"], a["eingabe"]) for a in item["antworten"]] == [
        ("confirm", "Bestätigen (08:12)", None),
        ("minus_5", "−5 min", None),
        ("plus_5", "+5 min", None),
        ("time", "Andere Zeit …", "8:05"),
        ("other_location", "Anderer Ort", None),
        ("ignore", "Ignorieren", None),
    ]

    # the 15 minute answers of older automations keep their meaning
    for answer, minute in (("minus_5", 7), ("plus_5", 12), ("plus_15", 27), ("minus_15", 12)):
        await hass.services.async_call(
            DOMAIN,
            "respond_suggestion",
            {"vorschlag_id": item["id"], "antwort": answer},
            blocking=True,
        )
        assert coordinator.assistant.get(item["id"]).proposed_at == _at(8, minute)

    # other location → the card shows the locations
    await hass.services.async_call(
        DOMAIN,
        "respond_suggestion",
        {"vorschlag_id": item["id"], "antwort": "other_location"},
        blocking=True,
    )
    await hass.async_block_till_done()
    (item,) = hass.states.get(sensor).attributes["vorschlaege"]
    assert [a["antwort"] for a in item["antworten"]] == [
        "homeoffice",
        "office",
        "business_trip",
        "cancel",
    ]
    await hass.services.async_call(
        DOMAIN,
        "respond_suggestion",
        {"vorschlag_id": item["id"], "antwort": "cancel"},
        blocking=True,
    )
    # other time from the time field of the card
    await hass.services.async_call(
        DOMAIN,
        "respond_suggestion",
        {"vorschlag_id": item["id"], "antwort": "time", "zeitpunkt": "08:03"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert coordinator.open_session.start == _at(8, 3)
    assert coordinator.open_session.location == Location.HOMEOFFICE
