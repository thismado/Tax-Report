"""Tests for the WebSocket commands of the settings card."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.arbeitszeit_steuer import settings_page
from custom_components.arbeitszeit_steuer.config_flow import PAGES
from custom_components.arbeitszeit_steuer.const import (
    CONF_DAILY_TARGET_HOURS,
    CONF_DISTANCE_KM,
    CONF_HOLIDAY_CALENDAR,
    CONF_LAPTOP_ENTITY,
    CONF_NOTIFY_SERVICE,
    CONF_TAX_OVERRIDES,
    CONF_WORKDAYS,
    Location,
)
from custom_components.arbeitszeit_steuer.settings_page import async_settings_payload

from .conftest import SetupIntegration


async def _client(hass_ws_client, hass: HomeAssistant, freezer: FrozenDateTimeFactory, real, *a):
    """Connect at the real time (the access token is not valid before it was issued)."""
    test_time = dt_util.utcnow()
    freezer.move_to(real)
    client = await hass_ws_client(hass, *a)
    freezer.move_to(test_time)
    return client


async def _call(client, **msg) -> dict:
    await client.send_json_auto_id(msg)
    return await client.receive_json()


def _section(settings: dict, section_id: str) -> dict:
    return next(s for s in settings["sections"] if s["id"] == section_id)


async def test_settings_sections(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """All stored sections of the options dialog, translated, with values and live state."""
    real = dt_util.utcnow()
    hass.states.async_set("device_tracker.laptop", "home")
    hass.states.async_set("person.mado", "Büro")
    hass.states.async_set("zone.buero", "1", {"friendly_name": "Büro"})
    await setup_integration(**{CONF_LAPTOP_ENTITY: "device_tracker.laptop"})
    client = await _client(hass_ws_client, hass, freezer, real)

    msg = await _call(client, type="arbeitszeit_steuer/settings", language="de")
    assert msg["success"]
    settings = msg["result"]
    assert settings["can_edit"] is True
    expected = [f"{page}.{s.key}" for page, items in PAGES.items() for s in items if s.store]
    assert [s["id"] for s in settings["sections"]] == expected

    target = _section(settings, "worktime.target")
    assert target["title"] == "Tagessoll & Pausen"
    assert target["page_title"] == "Arbeitszeit & Arbeitstage"
    field = target["fields"][0]
    assert field["name"] == CONF_DAILY_TARGET_HOURS
    assert field["label"] == "Soll je Arbeitstag"
    assert field["selector"]["number"]["step"] == 0.25
    assert target["values"][CONF_DAILY_TARGET_HOURS] == 8.0

    workdays = _section(settings, "worktime.workdays")["fields"][0]
    assert workdays["options"][0] == {"value": "mon", "label": "Montag"}
    person = _section(settings, "general.person")
    assert person["values"] == {"person": "person.mado", CONF_DISTANCE_KM: 25}
    assert "description" in _section(settings, "car_tax.car")

    years = [y["year"] for y in settings["tax_years"]]
    assert years == [2025, 2026]
    tax = settings["tax_years"][1]
    assert tax["title"] == "Steuerparameter 2026"
    assert tax["values"]["commute_rate_first_20_km"] == 0.38
    assert tax["custom"] is False

    assert settings["quick"][0] == {"section": "worktime.target", "name": CONF_DAILY_TARGET_HOURS}
    live = settings["live"]
    assert live["laptop"]["state"] == "home"
    assert live["office_zone"]["inside"] is True

    msg = await _call(client, type="arbeitszeit_steuer/settings", language="en", extra_years=[2030])
    settings = msg["result"]
    assert _section(settings, "worktime.target")["title"] == "Daily target & breaks"
    assert [y["year"] for y in settings["tax_years"]] == [2025, 2026, 2030]


async def test_update_section(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """Saving validates like the dialog; live keys apply without a reload."""
    real = dt_util.utcnow()
    entry = await setup_integration()
    coordinator = entry.runtime_data
    client = await _client(hass_ws_client, hass, freezer, real)

    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="worktime.workdays",
        values={CONF_WORKDAYS: []},
        language="de",
    )
    assert msg["success"]
    assert msg["result"]["saved"] is False
    assert msg["result"]["errors"] == {CONF_WORKDAYS: "Wähle mindestens einen Arbeitstag."}

    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="worktime.target",
        values={CONF_DAILY_TARGET_HOURS: 40},
        language="en",
    )
    assert msg["result"]["errors"] == {CONF_DAILY_TARGET_HOURS: "Invalid value."}

    # partial update of a live key: no reload
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="worktime.target",
        values={CONF_DAILY_TARGET_HOURS: 7.5},
    )
    assert msg["result"]["saved"] is True
    assert (
        _section(msg["result"]["settings"], "worktime.target")["values"][CONF_DAILY_TARGET_HOURS]
        == 7.5
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_DAILY_TARGET_HOURS] == 7.5
    assert entry.runtime_data is coordinator

    # an optional field is cleared with None; other options reload
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "keywords_free": "Gleittag"}
    )
    await hass.async_block_till_done()
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="worktime.absence",
        values={"keywords_free": None, "keywords_vacation": "Urlaub, Ferien"},
    )
    assert msg["result"]["saved"] is True
    await hass.async_block_till_done()
    assert "keywords_free" not in entry.options
    assert entry.options["keywords_vacation"] == "Urlaub, Ferien"
    assert entry.runtime_data is not coordinator

    msg = await _call(
        client, type="arbeitszeit_steuer/settings/update", section="car_tax.tax", values={}
    )
    assert msg["error"]["code"] == "invalid_section"


async def test_update_tax_year(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """Only differences to the defaults are stored; defaults remove the year again."""
    real = dt_util.utcnow()
    entry = await setup_integration()
    client = await _client(hass_ws_client, hass, freezer, real)
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="tax_year:2027",
        values={"home_office_rate": 7},
    )
    assert msg["result"]["saved"] is True
    await hass.async_block_till_done()
    assert entry.options[CONF_TAX_OVERRIDES] == {"2027": {"home_office_rate": 7}}
    years = msg["result"]["settings"]["tax_years"]
    assert [y["year"] for y in years] == [2025, 2026, 2027]
    assert years[2]["custom"] is True

    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="tax_year:2027",
        values={"home_office_rate": 6},
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_TAX_OVERRIDES] == {}

    msg = await _call(
        client, type="arbeitszeit_steuer/settings/update", section="tax_year:1999", values={}
    )
    assert msg["error"]["code"] == "invalid_section"


class _Unloaded:
    """Stands for ``runtime_data`` of an entry that a reload just unloaded."""

    def __getattr__(self, name: str):
        raise AttributeError(f"runtime_data.{name} used after saving")


async def test_update_answers_without_the_saved_entry(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """Saving a non-live section answers although the reload unloads the entry.

    HA starts the update listener eagerly; in a real instance its reload can
    unload the entry before ``async_update_entry`` returns. So the answer must
    not use the entry's runtime data after saving. Slow translations must not
    break the answer or the subscription either.
    """
    real = dt_util.utcnow()
    entry = await setup_integration()
    original_texts = settings_page._async_texts
    original_update = hass.config_entries.async_update_entry

    async def slow_texts(hass: HomeAssistant, language: str):
        texts = await original_texts(hass, language)
        for _ in range(100):
            await asyncio.sleep(0)
        return texts

    unloaded = _Unloaded()

    def update_and_unload(changed_entry, **kwargs):
        coordinator = changed_entry.runtime_data
        result = original_update(changed_entry, **kwargs)
        object.__setattr__(changed_entry, "runtime_data", unloaded)

        def restore() -> None:
            if getattr(changed_entry, "runtime_data", None) is unloaded:
                object.__setattr__(changed_entry, "runtime_data", coordinator)

        hass.loop.call_soon(restore)
        return result

    client = await _client(hass_ws_client, hass, freezer, real)
    with (
        patch.object(settings_page, "_async_texts", slow_texts),
        patch.object(hass.config_entries, "async_update_entry", update_and_unload),
    ):
        msg = await _call(client, type="arbeitszeit_steuer/subscribe_settings")
        assert msg["success"]
        await client.receive_json()
        update = {
            "type": "arbeitszeit_steuer/settings/update",
            "section": "tax_year:2027",
            "values": {"home_office_rate": 7},
            "extra_years": [2030],
        }
        await client.send_json_auto_id(update)
        result = await client.receive_json()
        assert result["id"] == update["id"]
        assert result["success"], result
        assert result["result"]["saved"] is True
        years = result["result"]["settings"]["tax_years"]
        assert [y["year"] for y in years] == [2025, 2026, 2027, 2030]
        assert years[2]["custom"] is True

        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert entry.options[CONF_TAX_OVERRIDES] == {"2027": {"home_office_rate": 7}}
        # the reloaded entry pushes the settings again
        event = await client.receive_json()
        assert event["type"] == "event"
        assert event["event"]["tax_years"][2]["custom"] is True


async def test_non_admin_reads_only(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
    hass_read_only_access_token: str,
) -> None:
    """Users without admin rights see the settings but cannot change them."""
    real = dt_util.utcnow()
    entry = await setup_integration()
    client = await _client(hass_ws_client, hass, freezer, real, hass_read_only_access_token)
    msg = await _call(client, type="arbeitszeit_steuer/settings")
    assert msg["result"]["can_edit"] is False
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/update",
        section="worktime.target",
        values={CONF_DAILY_TARGET_HOURS: 6},
    )
    assert msg["error"]["code"] == "unauthorized"
    msg = await _call(client, type="arbeitszeit_steuer/settings/test_notification")
    assert msg["error"]["code"] == "unauthorized"
    assert CONF_DAILY_TARGET_HOURS not in entry.options


async def test_subscription_follows_changes(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """Changes by a setting entity are pushed to the card."""
    real = dt_util.utcnow()
    entry = await setup_integration()
    client = await _client(hass_ws_client, hass, freezer, real)
    msg = await _call(client, type="arbeitszeit_steuer/subscribe_settings")
    assert msg["success"]
    first = await client.receive_json()
    assert _section(first["event"], "worktime.workdays")["values"][CONF_WORKDAYS] == [
        "mon",
        "tue",
        "wed",
        "thu",
        "fri",
    ]
    entry.runtime_data.async_set_options({CONF_WORKDAYS: ["mon", "tue"]})
    await hass.async_block_till_done()
    event = await client.receive_json()
    assert _section(event["event"], "worktime.workdays")["values"][CONF_WORKDAYS] == [
        "mon",
        "tue",
    ]


async def test_answer_is_not_older_than_the_push(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """The saved values come with the answer, pushed settings only after it."""
    real = dt_util.utcnow()
    await setup_integration()
    client = await _client(hass_ws_client, hass, freezer, real)
    msg = await _call(client, type="arbeitszeit_steuer/subscribe_settings")
    assert msg["success"]
    assert (await client.receive_json())["event"]["live"]["holiday_source"] is False
    for section, values in (
        ("worktime.absence", {CONF_HOLIDAY_CALENDAR: "calendar.feiertage"}),  # reloads
        ("worktime.target", {CONF_DAILY_TARGET_HOURS: 7}),  # live
    ):
        # the next message is the answer, not the push
        msg = await _call(
            client, type="arbeitszeit_steuer/settings/update", section=section, values=values
        )
        assert msg["type"] == "result"
        assert msg["result"]["settings"]["live"]["holiday_source"] is True
        await hass.async_block_till_done()
        # asking again: the push is already waiting in front of the new answer
        msg = await _call(client, type="arbeitszeit_steuer/settings")
        assert msg["type"] == "event"
        assert msg["event"]["live"]["holiday_source"] is True
        assert values.items() <= _section(msg["event"], section)["values"].items()
        assert (await client.receive_json())["type"] == "result"


async def test_test_notification(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """A test message goes to the entered or the saved service."""
    real = dt_util.utcnow()
    calls = async_mock_service(hass, "notify", "mobile_app_iphone")
    await setup_integration()
    client = await _client(hass_ws_client, hass, freezer, real)
    msg = await _call(client, type="arbeitszeit_steuer/settings/test_notification")
    assert msg["error"]["code"] == "no_notify_service"
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/test_notification",
        service="notify.mobile_app_iphone",
        language="de",
    )
    assert msg["result"] == {"service": "notify.mobile_app_iphone"}
    assert calls[0].data["title"] == "Test von Arbeitszeit & Steuer"
    assert calls[0].data["data"]["url"] == "/arbeitszeit-steuer/0"
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/test_notification",
        service="notify.mobile_app_missing",
    )
    assert msg["error"]["code"] == "send_failed"


async def test_preview(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    hass_ws_client,
) -> None:
    """ "Fertig um" for a changed target and break rule, without saving."""
    real = dt_util.utcnow()
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00")
    await entry.runtime_data.async_start(Location.OFFICE)
    client = await _client(hass_ws_client, hass, freezer, real)
    msg = await _call(client, type="arbeitszeit_steuer/settings/preview")
    assert msg["result"]["reached_at"] == "2026-03-02T16:30:00+01:00"
    assert msg["result"]["presence_minutes"] == 510
    msg = await _call(
        client,
        type="arbeitszeit_steuer/settings/preview",
        values={CONF_DAILY_TARGET_HOURS: 5.5},
    )
    assert msg["result"]["reached_at"] == "2026-03-02T13:30:00+01:00"
    assert msg["result"]["break_minutes"] == 0
    assert entry.options.get(CONF_DAILY_TARGET_HOURS) is None
    assert entry.options.get(CONF_NOTIFY_SERVICE) is None


FIXTURE = Path(__file__).parent / "frontend" / "settings.json"


async def test_frontend_fixture(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """The payload of the browser test is what the backend sends.

    Regenerate with ``UPDATE_FIXTURES=1 pytest tests/test_settings_page.py``.
    """
    hass.states.async_set("person.anna", "home", {"friendly_name": "Anna"})
    hass.states.async_set("zone.buero", "0", {"friendly_name": "Büro"})
    hass.states.async_set("device_tracker.laptop", "home", {"friendly_name": "Firmenlaptop"})
    hass.states.async_set("calendar.feiertage", "off", {"friendly_name": "Feiertage"})
    hass.states.async_set("calendar.urlaub", "off", {"friendly_name": "Urlaub"})
    hass.states.async_set("light.buero", "off", {"friendly_name": "Bürolampe"})
    entry = await setup_integration(
        person="person.anna",
        laptop_entity="device_tracker.laptop",
        notify_service="notify.mobile_app_iphone",
        holiday_calendar="calendar.feiertage",
        absence_calendars=["calendar.urlaub"],
        keywords_vacation="Urlaub",
        actions_homeoffice_start=["light.buero"],
        tax_overrides={"2026": {"home_office_rate": 6.5}},
    )
    await entry.runtime_data.async_start(Location.OFFICE)
    payload = {}
    for language in ("de", "en"):
        data = await async_settings_payload(hass, language, True)
        assert data is not None
        data["entry_id"] = "e1"
        data["live"]["laptop"]["since"] = "2026-03-02T07:12:00+00:00"
        data["live"]["notify_services"] = ["notify.mobile_app_iphone"]
        payload[language] = data
    if os.environ.get("UPDATE_FIXTURES"):
        FIXTURE.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    assert json.loads(FIXTURE.read_text()) == payload
