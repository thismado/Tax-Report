"""Tests for serving the Lovelace cards."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant

from custom_components.arbeitszeit_steuer.cards import CARDS_URL

from .conftest import SetupIntegration


async def test_cards_are_served(
    hass: HomeAssistant, setup_integration: SetupIntegration, hass_client_no_auth
) -> None:
    """The module is registered for every frontend and served as a static file."""
    await setup_integration()
    urls = [url for url in hass.data[DATA_EXTRA_MODULE_URL].urls if url.startswith(CARDS_URL)]
    assert len(urls) == 1
    assert "?v=0.2.0-" in urls[0]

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
    ):
        assert tag in body


def test_card_version_matches_manifest() -> None:
    """The version shown by the module is the one of the integration."""
    base = Path(__file__).parent.parent / "custom_components" / "arbeitszeit_steuer"
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    module = (base / "frontend" / "arbeitszeit-steuer.js").read_text(encoding="utf-8")
    assert f'const VERSION = "{manifest["version"]}";' in module
