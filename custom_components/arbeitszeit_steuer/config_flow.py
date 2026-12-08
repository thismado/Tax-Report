"""Config flow (placeholder, replaced in the next step)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class ArbeitszeitConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow."""

    VERSION = 1
