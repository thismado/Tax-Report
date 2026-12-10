"""Serve the Lovelace cards of the integration.

The JavaScript module is registered as an extra module of the frontend, so the
cards work without adding a dashboard resource by hand.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

CARDS_FILE = Path(__file__).parent / "frontend" / "arbeitszeit-steuer.js"
CARDS_URL = f"/{DOMAIN}/arbeitszeit-steuer.js"


async def async_setup_cards(hass: HomeAssistant) -> None:
    """Register the static path and load the module in every frontend."""
    integration = await async_get_integration(hass, DOMAIN)
    mtime = await hass.async_add_executor_job(lambda: int(CARDS_FILE.stat().st_mtime))
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(CARDS_FILE), cache_headers=False)]
    )
    # the version query makes browsers load a new file after an update
    frontend.add_extra_js_url(hass, f"{CARDS_URL}?v={integration.version}-{mtime}")
