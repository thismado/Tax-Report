"""Tests for the WebSocket commands of the cards."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.arbeitszeit_steuer.const import DOMAIN, Location, Source
from custom_components.arbeitszeit_steuer.websocket import key_for_unique_id

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, day, hour, minute, tzinfo=TZ)


async def _connect(hass_ws_client, hass: HomeAssistant, freezer: FrozenDateTimeFactory, real):
    """Connect at the real time (the access token is not valid before it was issued)."""
    test_time = dt_util.utcnow()
    freezer.move_to(real)
    client = await hass_ws_client(hass)
    freezer.move_to(test_time)
    return client


def test_key_for_unique_id() -> None:
    """Unique ids map to the keys of the cards."""
    assert key_for_unique_id("abc", "abc_work_today") == "work_today"
    assert key_for_unique_id("abc", "abc_tax_current_office_days") == "tax_current.office_days"
    assert key_for_unique_id("abc", "abc_tax_previous_difference") == "tax_previous.difference"
    assert key_for_unique_id("abc", "other_work_today") is None


async def test_entities_mapping(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """All entities are resolved by key; renames and disabling are followed."""
    real = dt_util.utcnow()
    entry = await setup_integration()
    client = await _connect(hass_ws_client, hass, freezer, real)
    registry = er.async_get(hass)

    def _eid(platform: str, unique: str) -> str | None:
        return registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{unique}")

    await client.send_json_auto_id({"type": "arbeitszeit_steuer/entities"})
    msg = await client.receive_json()
    assert msg["success"]
    result = msg["result"]
    assert result["entry_id"] == entry.entry_id
    entities = result["entities"]
    work_today = _eid("sensor", "work_today")
    assert entities["work_today"] == work_today
    assert entities["work_active"] == _eid("switch", "work_active")
    assert entities["tax_current.office_days"] == _eid("sensor", "tax_current_office_days")
    assert entities["tax_previous.office_days"] == _eid("sensor", "tax_previous_office_days")
    assert entities["work_location"] == _eid("select", "work_location")
    assert entities["forgotten"] == _eid("binary_sensor", "forgotten")
    assert entities["apple_home_office"] == _eid("switch", "apple_home_office")
    assert len(entities) == len(er.async_entries_for_config_entry(registry, entry.entry_id))

    # subscribe, then rename one entity and disable another
    await client.send_json_auto_id({"type": "arbeitszeit_steuer/subscribe_entities"})
    msg = await client.receive_json()
    assert msg["success"]
    sub_id = msg["id"]
    msg = await client.receive_json()
    assert msg["id"] == sub_id
    assert msg["event"]["entities"]["work_today"] == work_today

    registry.async_update_entity(work_today, new_entity_id="sensor.my_work")
    await hass.async_block_till_done()
    msg = await client.receive_json()
    assert msg["event"]["entities"]["work_today"] == "sensor.my_work"

    registry.async_update_entity(
        entities["tax_previous.office_days"], disabled_by=er.RegistryEntryDisabler.USER
    )
    await hass.async_block_till_done()
    msg = await client.receive_json()
    assert msg["event"]["entities"]["tax_previous.office_days"] is None


async def test_day(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """Sessions, breaks and the running session of a day."""
    real = dt_util.utcnow()
    entry = await setup_integration(at="2026-03-03T08:00:00+01:00")
    client = await _connect(hass_ws_client, hass, freezer, real)
    coordinator = entry.runtime_data
    await coordinator.async_correct_session(
        _at(2, 0).date(), _at(2, 8).time(), _at(2, 12).time(), Location.OFFICE, "nachgetragen"
    )
    await coordinator.async_correct_session(
        _at(2, 0).date(), _at(2, 13).time(), _at(2, 17).time(), Location.OFFICE
    )
    pause = await coordinator.async_add_break(_at(2, 0).date(), None, None, 15)
    running = await coordinator.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(3, 9))

    await client.send_json_auto_id({"type": "arbeitszeit_steuer/day", "datum": "2026-03-02"})
    msg = await client.receive_json()
    assert msg["success"]
    day = msg["result"]
    assert day["date"] == "2026-03-02"
    assert day["today"] is False
    assert day["day_type"] == "office"
    assert [(s["start"][11:16], s["end"][11:16], s["location"]) for s in day["sessions"]] == [
        ("08:00", "12:00", "office"),
        ("13:00", "17:00", "office"),
    ]
    assert day["sessions"][0]["note"] == "nachgetragen"
    assert day["breaks"] == [
        {
            "id": pause.id,
            "start": None,
            "end": None,
            "minutes": 15,
            "source": "service",
            "note": None,
        }
    ]
    assert day["net_minutes"] == 480 - 15
    assert day["open_session"]["id"] == running.id

    await client.send_json_auto_id({"type": "arbeitszeit_steuer/day"})
    msg = await client.receive_json()
    today = msg["result"]
    assert today["today"] is True
    (span,) = today["sessions"]
    assert span["id"] == running.id
    assert span["open"] is True
    assert span["end"] is None
    assert today["net_minutes"] == 60


async def test_day_with_trip(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """A day of a business trip carries the trip with its evaluation."""
    real = dt_util.utcnow()
    entry = await setup_integration(at="2026-03-05T08:00:00+01:00")
    client = await _connect(hass_ws_client, hass, freezer, real)
    coordinator = entry.runtime_data
    trip = await coordinator.async_correct_trip(
        None, _at(2, 7), _at(4, 19), note="Hamburg", places={"2026-03-03": "Hamburg – Kunde A"}
    )
    trip.streets = {"2026-03-03": "Musterstraße 5"}

    await client.send_json_auto_id({"type": "arbeitszeit_steuer/day", "datum": "2026-03-03"})
    day = (await client.receive_json())["result"]
    assert day["day_type"] == "business_trip"
    info = day["trip"]
    assert info["id"] == trip.id
    assert (info["open"], info["multi_day"], info["overnight"], info["meals"]) == (
        False,
        True,
        None,
        None,
    )
    assert info["note"] == "Hamburg"
    assert [(d["date"], d["kind"], d["allowance"], d["meals"]) for d in info["days"]] == [
        ("2026-03-02", "first", 14.0, ""),
        ("2026-03-03", "full", 28.0, "f"),
        ("2026-03-04", "last", 14.0, "f"),
    ]
    assert (info["net"], info["reimbursed_total"], info["deductible"]) == (44.8, 44.8, 0.0)
    assert info["unlimited"] is False
    assert [(d["place"], d["street"], d["expired"]) for d in info["days"]] == [
        (None, None, False),
        ("Hamburg – Kunde A", "Musterstraße 5", False),
        (None, None, False),
    ]
    assert day["places"] == ["Hamburg – Kunde A"]

    await client.send_json_auto_id({"type": "arbeitszeit_steuer/day", "datum": "2026-03-05"})
    assert (await client.receive_json())["result"]["trip"] is None

    open_trip = await coordinator.async_trip_start(_at(5, 7), Source.UI)
    await client.send_json_auto_id({"type": "arbeitszeit_steuer/day"})
    info = (await client.receive_json())["result"]["trip"]
    assert (info["id"], info["open"], info["end"]) == (open_trip.id, True, None)
    assert info["days"] == [{"date": "2026-03-05", "place": None, "street": None}]
