"""The example dashboard and scripts must match the integration."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import re
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml
import yaml

from custom_components.arbeitszeit_steuer.const import DOMAIN, DayType, Location

from .conftest import SetupIntegration
from .test_entities import GERMAN_ENTITY_IDS, TAX_SUFFIXES

ROOT = Path(__file__).parent.parent
DASHBOARD = ROOT / "examples" / "lovelace" / "arbeitszeit.yaml"
SCRIPTS = ROOT / "examples" / "scripts" / "arbeitszeit.yaml"
SERVICES = ROOT / "custom_components" / DOMAIN / "services.yaml"
TZ = ZoneInfo("Europe/Berlin")

_ENTITY_RE = re.compile(r"\b(?:sensor|binary_sensor|switch|select|script)\.[a-z0-9_]+")


def _walk(node: Any) -> list[Any]:
    if isinstance(node, dict):
        return [node, *(item for value in node.values() for item in _walk(value))]
    if isinstance(node, list):
        return [item for value in node for item in _walk(value)]
    return [node]


def _known_ids() -> set[str]:
    ids = set(GERMAN_ENTITY_IDS)
    for device in ("steuer_laufendes_jahr", "steuer_vorjahr"):
        ids |= {f"sensor.{device}_{suffix}" for suffix in TAX_SUFFIXES}
    scripts = yaml.safe_load(SCRIPTS.read_text(encoding="utf-8"))
    return ids | {f"script.{key}" for key in scripts}


def test_dashboard_entities_and_actions() -> None:
    """Every entity id and action of the dashboard exists."""
    text = DASHBOARD.read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    assert config["views"][0]["title"] == "Heute"
    assert "path" not in config["views"][0]  # notification link /dashboard-arbeitszeit/0

    strings = [node for node in _walk(config) if isinstance(node, str)]
    used = {match for value in strings for match in _ENTITY_RE.findall(value)}
    assert used, "no entities found"
    assert used <= _known_ids(), used - _known_ids()

    services = set(yaml.safe_load(SERVICES.read_text(encoding="utf-8")))
    actions = [
        node["perform_action"]
        for node in _walk(config)
        if isinstance(node, dict) and "perform_action" in node
    ]
    assert actions
    for action in actions:
        domain, service = action.split(".")
        assert domain == DOMAIN
        assert service in services

    gauges = [n for n in _walk(config) if isinstance(n, dict) and n.get("type") == "gauge"]
    assert len(gauges) == 2
    for gauge in gauges:
        assert gauge["severity"] == {"green": 0, "yellow": 150, "red": 180}


async def _setup_scripts(hass: HomeAssistant) -> None:
    scripts = await hass.async_add_executor_job(load_yaml, str(SCRIPTS))
    assert await async_setup_component(hass, "persistent_notification", {})
    assert await async_setup_component(hass, "script", {"script": scripts})
    await hass.async_block_till_done()


async def test_script_add_session(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Form values of the time and date selectors reach the service."""
    entry = await setup_integration()
    await _setup_scripts(hass)
    await hass.services.async_call(
        "script",
        "arbeitszeit_nachtragen",
        {"datum": "2026-02-27", "start": "07:30:00", "ende": "16:15:00", "ort": "office"},
        blocking=True,
    )
    await hass.async_block_till_done()
    sessions = entry.runtime_data.ledger.sessions(date(2026, 2, 27))
    assert [(s.start, s.end, s.location) for s in sessions] == [
        (
            datetime(2026, 2, 27, 7, 30, tzinfo=TZ),
            datetime(2026, 2, 27, 16, 15, tzinfo=TZ),
            Location.OFFICE,
        )
    ]


async def test_script_break_and_day_type(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Empty optional fields are left out."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await _setup_scripts(hass)
    await hass.services.async_call(
        "script",
        "arbeitszeit_nachtragen",
        {"datum": "2026-02-27", "start": "08:00", "ende": "17:00", "ort": "homeoffice"},
        blocking=True,
    )
    await hass.services.async_call(
        "script",
        "arbeitszeit_pause_nachtragen",
        {"datum": "2026-02-27", "dauer": 50},
        blocking=True,
    )
    await hass.services.async_call(
        "script",
        "arbeitszeit_tagestyp_setzen",
        {"datum": "2026-02-26", "typ": "vacation", "begruendung": "Brückentag"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert [b.minutes for b in coordinator.ledger.breaks(date(2026, 2, 27))] == [50]
    assert coordinator.ledger.user_day_type(date(2026, 2, 26)) == DayType.VACATION


async def test_script_export(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """The export script writes the files and reports them."""
    await setup_integration()
    await _setup_scripts(hass)
    await hass.services.async_call(
        "script",
        "arbeitszeit_exportieren",
        {"von": "2026-03-01", "bis": "2026-03-02"},
        blocking=True,
    )
    await hass.async_block_till_done()
    notifications = [
        n
        for n in hass.data.get("persistent_notification", {}).values()
        if n.get("title") == "Export fertig"
    ]
    assert notifications
    assert "sitzungen_2026-03-01_2026-03-02.csv" in notifications[0]["message"]
