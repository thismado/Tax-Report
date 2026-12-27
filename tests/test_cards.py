"""Tests for serving the Lovelace cards."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components import persistent_notification
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant

from custom_components.arbeitszeit_steuer.cards import (
    CARDS_URL,
    DATA_CARDS_VERSION,
    RELOAD_NOTIFICATION_ID,
    STATE_CARDS_VERSION,
)
from custom_components.arbeitszeit_steuer.const import DOMAIN

from .conftest import SetupIntegration


async def test_cards_are_served(
    hass: HomeAssistant, setup_integration: SetupIntegration, hass_client_no_auth
) -> None:
    """The module is registered for every frontend and served as a static file."""
    await setup_integration()
    urls = [url for url in hass.data[DATA_EXTRA_MODULE_URL].urls if url.startswith(CARDS_URL)]
    assert len(urls) == 1
    assert "?v=0.9.0-" in urls[0]

    client = await hass_client_no_auth()
    response = await client.get(urls[0])
    assert response.status == 200
    body = await response.text()
    for tag in (
        "arbeitszeit-steuer-entity-card",
        "arbeitszeit-steuer-status-card",
        "arbeitszeit-steuer-suggestions-card",
        "arbeitszeit-steuer-correction-card",
        "arbeitszeit-steuer-tax-card",
        "arbeitszeit-steuer-settings-card",
    ):
        assert tag in body


def test_card_version_matches_manifest() -> None:
    """The version shown by the module is the one of the integration."""
    base = Path(__file__).parent.parent / "custom_components" / "arbeitszeit_steuer"
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    module = (base / "frontend" / "arbeitszeit-steuer.js").read_text(encoding="utf-8")
    assert f'const VERSION = "{manifest["version"]}";' in module


def _notifications(hass: HomeAssistant) -> dict:
    return persistent_notification._async_get_or_create_notifications(hass)


async def test_reload_notice_once_per_version(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Installing or updating the cards asks once to reload the page."""
    hass.config.language = "de"
    entry = await setup_integration()
    notification = _notifications(hass)[RELOAD_NOTIFICATION_ID]
    assert notification["title"] == "Arbeitszeit & Steuer: Seite neu laden"
    assert "Strg+Umschalt+R" in notification["message"]
    state = entry.runtime_data.storage.state
    assert state[STATE_CARDS_VERSION] == hass.data[DATA_CARDS_VERSION]

    # dismissed: not shown again after a restart with the same module
    persistent_notification.async_dismiss(hass, RELOAD_NOTIFICATION_ID)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert RELOAD_NOTIFICATION_ID not in _notifications(hass)

    # a new version of the module: shown again
    hass.data[DATA_CARDS_VERSION] = "0.10.0-1"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert RELOAD_NOTIFICATION_ID in _notifications(hass)
    stored = hass.config_entries.async_entries(DOMAIN)[0].runtime_data.storage.state
    assert stored[STATE_CARDS_VERSION] == "0.10.0-1"
