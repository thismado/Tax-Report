"""Tests for the Companion app: short status, feedback, status service and scripts."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.arbeitszeit_steuer.companion import UNRECORDED, status_info
from custom_components.arbeitszeit_steuer.const import DOMAIN, DayType, Location
from custom_components.arbeitszeit_steuer.sensor import SummarySensor

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")
NOTIFY = {"notify_service": "notify.mobile_app_iphone"}
# the template of docs/companion-app.md
WIDGET_TEMPLATE = (
    "{% set s = integration_entities('arbeitszeit_steuer')"
    " | select('is_state_attr', 'kurzstatus', true) | first %}"
    "{{ state_attr(s, 'zeile_1') }}"
)


def _summary_entity(hass: HomeAssistant) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, _unique("summary", hass))
    assert entity_id is not None
    return entity_id


def _unique(key: str, hass: HomeAssistant) -> str:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    return f"{entry.entry_id}_{key}"


async def _refresh(hass: HomeAssistant, freezer: FrozenDateTimeFactory, at: datetime) -> None:
    freezer.move_to(at)
    await hass.config_entries.async_entries(DOMAIN)[0].runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_summary_sensor(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Short status in German, found by the widget template after renaming."""
    hass.config.language = "de"
    entry = await setup_integration()
    entity_id = _summary_entity(hass)
    assert entity_id == "sensor.arbeitszeit_kurzstatus"
    state = hass.states.get(entity_id)
    assert state.state == "Nicht eingestempelt"
    assert state.attributes["kurzstatus"] is True
    assert state.attributes["zeile_2"] == "Heute 0:00 von 8:00 h"

    await hass.services.async_call(
        DOMAIN, "start", {"ort": "office", "zeitpunkt": "08:05"}, blocking=True
    )
    await _refresh(hass, freezer, datetime(2026, 3, 2, 12, 0, tzinfo=TZ))
    attributes = hass.states.get(entity_id).attributes
    assert hass.states.get(entity_id).state == "Büro · 3:55"
    assert attributes["zeile_1"] == "Büro seit 08:05"
    assert attributes["zeile_2"] == "Heute 3:55 von 8:00 h"
    assert attributes["zeile_3"] == "Soll erreicht um 16:35"
    assert attributes["text"] == "Büro seit 08:05 · Heute 3:55 von 8:00 h · Soll erreicht um 16:35"
    assert attributes["fortschritt"] == 0.49
    assert attributes["heute_h"] == 3.92
    assert attributes["soll_h"] == 8.0
    assert attributes["eingestempelt"] is True
    assert attributes["ort"] == "office"
    assert attributes["seit"] == "08:05"
    assert "kurz" not in attributes

    # renamed entity: the template still finds it
    er.async_get(hass).async_update_entity(entity_id, new_entity_id="sensor.mein_status")
    await hass.async_block_till_done()
    assert Template(WIDGET_TEMPLATE, hass).async_render() == "Büro seit 08:05"

    freezer.move_to(datetime(2026, 3, 2, 17, 0, tzinfo=TZ))
    await hass.services.async_call(DOMAIN, "stop", {"zeitpunkt": "16:45"}, blocking=True)
    await _refresh(hass, freezer, datetime(2026, 3, 2, 17, 0, tzinfo=TZ))
    state = hass.states.get("sensor.mein_status")
    assert state.state == "Feierabend · 8:10"
    assert state.attributes["zeile_1"] == "Feierabend 16:45"
    assert state.attributes["zeile_3"] == "Soll erreicht ✓ 16:35"
    assert state.attributes["fortschritt"] == 1.0
    assert state.attributes["eingestempelt"] is False
    assert entry.runtime_data.open_session is None

    # lines and values change every minute: not recorded
    assert {"zeile_1", "text", "heute_h", "fortschritt"} <= SummarySensor._unrecorded_attributes
    assert "kurzstatus" not in UNRECORDED


async def test_english_entity_id(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """The ID named in docs/companion-app.md for English installations."""
    hass.config.language = "en"
    await setup_integration()
    assert _summary_entity(hass) == "sensor.working_time_short_status"
    assert hass.states.get("sensor.working_time_short_status").state == "Not clocked in"


async def test_status_info_english_and_special_days(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """English lines; vacation, no target and a forgotten clock-out."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    await _refresh(hass, freezer, datetime(2026, 3, 2, 9, 30, tzinfo=TZ))
    info = status_info(coordinator.data, "en")
    assert info["kurz"] == "Home office · 1:30"
    assert info["zeile_1"] == "Home office since 08:00"
    assert info["zeile_2"] == "Today 1:30 of 8:00 h"
    assert info["zeile_3"] == "Target reached at 16:30"
    assert (
        status_info(dataclasses.replace(coordinator.data, forgotten=True), "en")["zeile_3"]
        == "Forgot to clock out?"
    )
    await coordinator.async_stop()

    await coordinator.async_set_day_type(datetime(2026, 3, 3).date(), DayType.VACATION)
    await _refresh(hass, freezer, datetime(2026, 3, 3, 10, 0, tzinfo=TZ))
    info = status_info(coordinator.data, "de")
    assert info["kurz"] == "Urlaub"
    assert info["zeile_2"] == "Heute 0:00 h"
    assert info["fortschritt"] == 0.0
    assert info["tagestyp"] == "vacation"
    # no target time: the balance of the week
    for minutes, text in ((-390, "Saldo Woche -6:30 h"), (75, "Saldo Woche +1:15 h")):
        data = dataclasses.replace(coordinator.data, saldo_week=minutes)
        assert status_info(data, "de")["zeile_3"] == text

    # Saturday: not a working day
    await _refresh(hass, freezer, datetime(2026, 3, 7, 10, 0, tzinfo=TZ))
    assert status_info(coordinator.data, "en")["zeile_1"] == "Free"


async def test_start_stop_feedback(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Scripts get a confirmation; "Feierabend" without a session answers instead of failing."""
    calls = async_mock_service(hass, "notify", "mobile_app_iphone")
    await setup_integration(**NOTIFY)
    await hass.services.async_call(
        DOMAIN,
        "start",
        {"ort": "office", "zeitpunkt": "08:05", "rueckmeldung": True},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert calls[-1].data["title"] == "Büro ab 08:05 gestempelt"
    assert calls[-1].data["message"] == "Per Skript. Anpassen im Dashboard."
    assert calls[-1].data["data"]["tag"] == "arbz_stamp"

    freezer.move_to(datetime(2026, 3, 2, 16, 45, tzinfo=TZ))
    await hass.services.async_call(DOMAIN, "stop", {"rueckmeldung": True}, blocking=True)
    await hass.async_block_till_done()
    assert calls[-1].data["title"] == "Feierabend 16:45 gestempelt"
    assert calls[-1].data["message"] == "Per Skript · heute 8,2 h. Anpassen im Dashboard."

    count = len(calls)
    response = await hass.services.async_call(
        DOMAIN, "stop", {"rueckmeldung": True}, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    assert response == {"sitzungen": []}
    assert len(calls) == count + 1
    assert calls[-1].data["title"] == "Nicht eingestempelt"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "stop", {}, blocking=True)
    # without the field: no notification
    await hass.services.async_call(DOMAIN, "start", {"ort": "homeoffice"}, blocking=True)
    await hass.async_block_till_done()
    assert len(calls) == count + 1

    freezer.move_to(datetime(2026, 3, 2, 16, 50, tzinfo=TZ))
    await hass.services.async_call(DOMAIN, "stop", {}, blocking=True)

    # Started and stopped in the same minute: no journal entry; the time comes
    # from the stop, not from the earlier home office session (16:50)
    freezer.move_to(datetime(2026, 3, 2, 17, 10, tzinfo=TZ))
    for service, data in (("start", {"ort": "homeoffice"}), ("stop", {})):
        await hass.services.async_call(
            DOMAIN, service, {**data, "rueckmeldung": True}, blocking=True
        )
        await hass.async_block_till_done()
    assert calls[-1].data["title"] == "Feierabend 17:10 gestempelt"


async def test_status_service(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """The response carries the status; the notification shows its lines."""
    hass.config.language = "de"
    calls = async_mock_service(hass, "notify", "mobile_app_iphone")
    entry = await setup_integration(**NOTIFY)
    await entry.runtime_data.async_start(Location.OFFICE)
    freezer.move_to(datetime(2026, 3, 2, 10, 15, tzinfo=TZ))
    response = await hass.services.async_call(
        DOMAIN, "status", {}, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    assert response["zeile_1"] == "Büro seit 08:00"
    assert response["zeile_2"] == "Heute 2:15 von 8:00 h"
    assert response["benachrichtigt"] is True
    assert calls[-1].data["title"] == "Büro seit 08:00"
    assert calls[-1].data["message"] == "Heute 2:15 von 8:00 h\nSoll erreicht um 16:30"
    assert calls[-1].data["data"]["tag"] == "arbz_status"

    count = len(calls)
    response = await hass.services.async_call(
        DOMAIN, "status", {"benachrichtigen": False}, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    assert response["benachrichtigt"] is False
    assert len(calls) == count


async def test_status_without_notify_service(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Without a notify service the status is only returned."""
    await setup_integration()
    response = await hass.services.async_call(
        DOMAIN, "status", {}, blocking=True, return_response=True
    )
    assert response["benachrichtigt"] is False
    assert response["zeile_1"] == "Not clocked in"


# ---------------------------------------------------------------------------
# create_scripts
# ---------------------------------------------------------------------------
EXISTING = """\
arbeitszeit_status:
  alias: Mein Status
  sequence:
    - action: arbeitszeit_steuer.status
licht_aus:
  alias: Licht aus
  sequence: []
"""


@pytest.fixture
def config_dir(hass: HomeAssistant, tmp_path: Path) -> Path:
    """A config folder of its own (the scripts are written to scripts.yaml)."""
    hass.config.config_dir = str(tmp_path)
    return tmp_path


async def test_create_scripts_config_only(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Only the configuration, in the language of the system."""
    hass.config.language = "de"
    await setup_integration()
    response = await hass.services.async_call(
        DOMAIN, "create_scripts", {"nur_konfiguration": True}, blocking=True, return_response=True
    )
    scripts = response["konfiguration"]
    assert list(scripts) == [
        "arbeitszeit_homeoffice",
        "arbeitszeit_buero",
        "arbeitszeit_dienstreise",
        "arbeitszeit_feierabend",
        "arbeitszeit_status",
    ]
    assert scripts["arbeitszeit_buero"]["alias"] == "Arbeitszeit: Büro"
    assert scripts["arbeitszeit_buero"]["sequence"] == [
        {"action": "arbeitszeit_steuer.start", "data": {"ort": "office", "rueckmeldung": True}}
    ]
    hass.config.language = "en"
    response = await hass.services.async_call(
        DOMAIN, "create_scripts", {"nur_konfiguration": True}, blocking=True, return_response=True
    )
    assert response["konfiguration"]["arbeitszeit_feierabend"]["alias"] == "Working time: Clock out"


async def test_create_scripts(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    config_dir: Path,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Missing scripts are added, existing ones kept; the scripts work."""
    hass.config.language = "de"
    calls = async_mock_service(hass, "notify", "mobile_app_iphone")
    entry = await setup_integration(**NOTIFY)
    (config_dir / "configuration.yaml").write_text("script: !include scripts.yaml\n")
    (config_dir / "scripts.yaml").write_text(EXISTING)
    assert await async_setup_component(hass, "script", {})

    response = await hass.services.async_call(
        DOMAIN, "create_scripts", {}, blocking=True, return_response=True
    )
    assert response["angelegt"] == [
        "arbeitszeit_homeoffice",
        "arbeitszeit_buero",
        "arbeitszeit_dienstreise",
        "arbeitszeit_feierabend",
    ]
    assert response["vorhanden"] == ["arbeitszeit_status"]
    assert "script.arbeitszeit_buero" in response["skripte"]
    text = (config_dir / "scripts.yaml").read_text()
    assert "alias: Mein Status" in text
    assert "licht_aus:" in text
    assert hass.states.get("script.arbeitszeit_buero").attributes["friendly_name"] == (
        "Arbeitszeit: Büro"
    )

    # the scripts stamp with feedback
    await hass.services.async_call("script", "arbeitszeit_buero", {}, blocking=True)
    await hass.async_block_till_done()
    assert entry.runtime_data.open_session.location == Location.OFFICE
    assert calls[-1].data["title"] == "Büro ab 08:00 gestempelt"
    freezer.move_to(datetime(2026, 3, 2, 12, 0, tzinfo=TZ))
    await hass.services.async_call("script", "arbeitszeit_feierabend", {}, blocking=True)
    await hass.async_block_till_done()
    assert entry.runtime_data.open_session is None
    assert calls[-1].data["title"] == "Feierabend 12:00 gestempelt"

    # a second call adds nothing
    response = await hass.services.async_call(
        DOMAIN, "create_scripts", {}, blocking=True, return_response=True
    )
    assert response["angelegt"] == []
    assert (config_dir / "scripts.yaml").read_text() == text


async def test_status_script_returns_the_status(
    hass: HomeAssistant, setup_integration: SetupIntegration, config_dir: Path
) -> None:
    """The status script answers callers that ask for a response (e.g. Shortcuts)."""
    hass.config.language = "de"
    async_mock_service(hass, "notify", "mobile_app_iphone")
    await setup_integration(**NOTIFY)
    (config_dir / "configuration.yaml").write_text("script: !include scripts.yaml\n")
    assert await async_setup_component(hass, "script", {})
    await hass.services.async_call(DOMAIN, "create_scripts", {}, blocking=True)
    response = await hass.services.async_call(
        "script", "arbeitszeit_status", {}, blocking=True, return_response=True
    )
    assert response["zeile_1"] == "Nicht eingestempelt"
    assert response["benachrichtigt"] is True


async def test_create_scripts_errors(
    hass: HomeAssistant, setup_integration: SetupIntegration, config_dir: Path
) -> None:
    """Script integration missing, file unreadable, file not included."""
    await setup_integration()
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(DOMAIN, "create_scripts", {}, blocking=True)
    assert err.value.translation_key == "scripts_not_loaded"
    assert not (config_dir / "scripts.yaml").exists()

    (config_dir / "configuration.yaml").write_text("script:\n")
    assert await async_setup_component(hass, "script", {})
    (config_dir / "scripts.yaml").write_text("broken: [\n")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(DOMAIN, "create_scripts", {}, blocking=True)
    assert err.value.translation_key == "scripts_file_unreadable"
    assert (config_dir / "scripts.yaml").read_text() == "broken: [\n"

    (config_dir / "scripts.yaml").unlink()
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(DOMAIN, "create_scripts", {}, blocking=True)
    assert err.value.translation_key == "scripts_not_included"
    assert "arbeitszeit_buero:" in (config_dir / "scripts.yaml").read_text()
