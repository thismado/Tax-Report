"""Serve the Lovelace cards of the integration.

The JavaScript module is registered as an extra module of the frontend, so the
cards work without adding a dashboard resource by hand.

The frontend loads extra modules only when the page is loaded, not when it
reconnects after a restart. After installing or updating the cards, open pages
show "Konfigurationsfehler" until they are reloaded; a notification says so
once per version of the module.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, persistent_notification
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

CARDS_FILE = Path(__file__).parent / "frontend" / "arbeitszeit-steuer.js"
CARDS_URL = f"/{DOMAIN}/arbeitszeit-steuer.js"
DATA_CARDS_VERSION: HassKey[str] = HassKey(f"{DOMAIN}_cards_version")
STATE_CARDS_VERSION = "cards_version"
RELOAD_NOTIFICATION_ID = f"{DOMAIN}_reload"

_RELOAD_TEXTS = {
    "de": (
        "Arbeitszeit & Steuer: Seite neu laden",
        "Die Karten der Integration wurden installiert oder aktualisiert. Lade die Seite von "
        "Home Assistant einmal komplett neu, sonst zeigen die Karten „Konfigurationsfehler“ "
        "oder „Custom element doesn't exist“:\n\n"
        "- Browser: Strg+Umschalt+R (Mac: Cmd+Umschalt+R)\n"
        "- Companion-App: die App ganz schließen und wieder öffnen\n\n"
        "Danach kannst du diese Meldung schließen.",
    ),
    "en": (
        "Arbeitszeit & Steuer: reload the page",
        "The cards of the integration were installed or updated. Reload the Home Assistant "
        'page once completely, otherwise the cards show "Configuration error" or '
        '"Custom element doesn\'t exist":\n\n'
        "- Browser: Ctrl+Shift+R (Mac: Cmd+Shift+R)\n"
        "- Companion app: close the app completely and open it again\n\n"
        "You can dismiss this message afterwards.",
    ),
}


async def async_setup_cards(hass: HomeAssistant) -> None:
    """Register the static path and load the module in every frontend."""
    integration = await async_get_integration(hass, DOMAIN)
    mtime = await hass.async_add_executor_job(lambda: int(CARDS_FILE.stat().st_mtime))
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(CARDS_FILE), cache_headers=False)]
    )
    # the version query makes browsers load a new file after an update
    version = f"{integration.version}-{mtime}"
    frontend.add_extra_js_url(hass, f"{CARDS_URL}?v={version}")
    hass.data[DATA_CARDS_VERSION] = version


def async_reload_notice(hass: HomeAssistant, state: dict[str, Any]) -> bool:
    """Ask once per module version to reload the page; returns whether ``state`` changed."""
    version = hass.data.get(DATA_CARDS_VERSION)
    if version is None or state.get(STATE_CARDS_VERSION) == version:
        return False
    language = "de" if (hass.config.language or "").startswith("de") else "en"
    title, message = _RELOAD_TEXTS[language]
    persistent_notification.async_create(hass, message, title, RELOAD_NOTIFICATION_ID)
    state[STATE_CARDS_VERSION] = version
    return True
