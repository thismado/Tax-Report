"""Tests for the dashboard created by the integration."""

from __future__ import annotations

import re
from typing import Any
from unittest.mock import patch

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
import pytest

from custom_components.arbeitszeit_steuer.const import CONF_DASHBOARD_PATH, DOMAIN
from custom_components.arbeitszeit_steuer.dashboard import (
    DASHBOARD_URL_PATH,
    ISSUE_DASHBOARD,
    ISSUE_SETTINGS_VIEW,
    SETTINGS_VIEW_PATH,
    STATE_DASHBOARD_CREATED,
    _async_ws_call,
    build_dashboard_config,
)
from custom_components.arbeitszeit_steuer.settings import merged_options
from custom_components.arbeitszeit_steuer.websocket import async_entity_map

from .conftest import SetupIntegration

ENTITY_ID = re.compile(r"^(sensor|switch|select|binary_sensor)\.")


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for item in value for s in _strings(item)]
    if isinstance(value, dict):
        return [s for item in value.values() for s in _strings(item)]
    return []


@pytest.fixture(autouse=True)
def admin(hass_admin_user) -> None:
    """An administrator exists (the owner in a real installation)."""


async def _stored(hass: HomeAssistant, url_path: str = DASHBOARD_URL_PATH) -> dict[str, Any]:
    return await hass.data[LOVELACE_DATA].dashboards[url_path].async_load(False)


@pytest.mark.parametrize("language", ["de", "en"])
async def test_config_has_only_keys(
    hass: HomeAssistant, setup_integration: SetupIntegration, language: str
) -> None:
    """No entity ids in the dashboard; every @key exists."""
    hass.config.language = language
    await setup_integration()
    config = build_dashboard_config(language)
    strings = _strings(config)
    assert not [s for s in strings if ENTITY_ID.match(s)]
    keys = {s[1:] for s in strings if s.startswith("@")}
    assert keys
    assert keys <= set(async_entity_map(hass))
    assert "path" not in config["views"][0]  # notifications link to /arbeitszeit-steuer/0
    assert config["title"] == ("Arbeitszeit" if language == "de" else "Working time")


async def test_created_once(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """The first setup creates the dashboard; a deleted one stays deleted."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    assert coordinator.storage.state[STATE_DASHBOARD_CREATED] is True
    assert await _stored(hass) == build_dashboard_config(hass.config.language)
    panels = hass.data["frontend_panels"]
    assert panels[DASHBOARD_URL_PATH].sidebar_icon == "mdi:briefcase-clock"
    assert coordinator.settings.get(CONF_DASHBOARD_PATH) == "/arbeitszeit-steuer/0"

    # the user deletes it
    items = await _async_ws_call(hass, {"type": "lovelace/dashboards/list"})
    (item,) = [i for i in items if i["url_path"] == DASHBOARD_URL_PATH]
    await _async_ws_call(hass, {"type": "lovelace/dashboards/delete", "dashboard_id": item["id"]})
    assert DASHBOARD_URL_PATH not in hass.data[LOVELACE_DATA].dashboards

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert DASHBOARD_URL_PATH not in hass.data[LOVELACE_DATA].dashboards

    # the service creates it again
    response = await hass.services.async_call(
        DOMAIN, "create_dashboard", {}, blocking=True, return_response=True
    )
    assert response["link"] == "/arbeitszeit-steuer/0"
    assert await _stored(hass) == response["konfiguration"]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "create_dashboard", {}, blocking=True)

    # another URL and title
    await hass.services.async_call(
        DOMAIN,
        "create_dashboard",
        {"url_path": "meine-zeit", "titel": "Meine Zeit"},
        blocking=True,
        return_response=True,
    )
    assert hass.data["frontend_panels"]["meine-zeit"].sidebar_title == "Meine Zeit"

    # only the configuration
    response = await hass.services.async_call(
        DOMAIN,
        "create_dashboard",
        {"nur_konfiguration": True},
        blocking=True,
        return_response=True,
    )
    assert response == {"konfiguration": build_dashboard_config(hass.config.language)}


async def test_existing_url_is_kept(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """A dashboard of the user at the same URL is not overwritten."""
    await setup_integration()  # creates it
    await hass.data[LOVELACE_DATA].dashboards[DASHBOARD_URL_PATH].async_save({"views": []})
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    entry.runtime_data.storage.state[STATE_DASHBOARD_CREATED] = False
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert await _stored(hass) == {"views": []}
    assert entry.runtime_data.storage.state[STATE_DASHBOARD_CREATED] is True


async def test_failure_creates_repair_issue(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """If Lovelace changes, a repair issue explains the way by hand."""
    with patch(
        "custom_components.arbeitszeit_steuer.dashboard.async_create_dashboard",
        side_effect=KeyError("dashboards"),
    ):
        entry = await setup_integration()
    assert entry.runtime_data.storage.state[STATE_DASHBOARD_CREATED] is False
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_DASHBOARD)
    assert issue is not None
    assert issue.translation_key == ISSUE_DASHBOARD

    # next start works and removes the issue
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.storage.state[STATE_DASHBOARD_CREATED] is True
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_DASHBOARD) is None


def test_old_default_path_is_migrated() -> None:
    """The link of version 0.1 points to the new dashboard."""
    assert (
        merged_options({CONF_DASHBOARD_PATH: "/dashboard-arbeitszeit/0"})[CONF_DASHBOARD_PATH]
        == "/arbeitszeit-steuer/0"
    )
    assert merged_options({CONF_DASHBOARD_PATH: "/mein-dash/1"})[CONF_DASHBOARD_PATH] == (
        "/mein-dash/1"
    )


async def _reload(hass: HomeAssistant) -> None:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


async def _old_dashboard(hass: HomeAssistant) -> dict[str, Any]:
    """The dashboard as version 0.2 created it (without the settings view)."""
    config = build_dashboard_config(hass.config.language)
    config["views"] = [v for v in config["views"] if v.get("path") != SETTINGS_VIEW_PATH]
    await hass.data[LOVELACE_DATA].dashboards[DASHBOARD_URL_PATH].async_save(config)
    return config


async def test_settings_view(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """New dashboards get the view "Einstellungen" with the settings card."""
    await setup_integration()
    views = (await _stored(hass))["views"]
    assert views[-1]["path"] == SETTINGS_VIEW_PATH
    assert views[-1]["title"] == "Settings"
    assert views[-1]["sections"][0]["cards"][0]["type"] == (
        "custom:arbeitszeit-steuer-settings-card"
    )
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW) is None


async def test_settings_view_repair(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """An older dashboard gets the view only when the repair is confirmed."""
    assert await async_setup_component(hass, "repairs", {})
    await setup_integration()
    old = await _old_dashboard(hass)
    await _reload(hass)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW)
    assert issue is not None
    assert issue.is_fixable
    assert await _stored(hass) == old  # nothing changed silently

    manager = repairs_flow_manager(hass)
    result = await manager.async_init(DOMAIN, context={"issue_id": ISSUE_SETTINGS_VIEW})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    result = await manager.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    stored = await _stored(hass)
    assert stored["views"][:-1] == old["views"]
    assert stored["views"][-1]["path"] == SETTINGS_VIEW_PATH
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW) is None
    await _reload(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW) is None


async def test_settings_view_not_offered(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """No repair for a deleted dashboard or when the card is used elsewhere."""
    assert await async_setup_component(hass, "repairs", {})
    await setup_integration()
    config = await _old_dashboard(hass)
    config["views"][0]["sections"][0]["cards"].append(
        {"type": "custom:arbeitszeit-steuer-settings-card"}
    )
    await hass.data[LOVELACE_DATA].dashboards[DASHBOARD_URL_PATH].async_save(config)
    await _reload(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW) is None

    await _old_dashboard(hass)
    await _reload(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW) is not None
    # deleted after the issue was created: the fix aborts
    items = await _async_ws_call(hass, {"type": "lovelace/dashboards/list"})
    item = next(i for i in items if i["url_path"] == DASHBOARD_URL_PATH)
    await _async_ws_call(hass, {"type": "lovelace/dashboards/delete", "dashboard_id": item["id"]})
    manager = repairs_flow_manager(hass)
    result = await manager.async_init(DOMAIN, context={"issue_id": ISSUE_SETTINGS_VIEW})
    result = await manager.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "dashboard_missing"
    await _reload(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_SETTINGS_VIEW) is None
