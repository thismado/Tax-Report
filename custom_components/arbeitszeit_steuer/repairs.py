"""Repairs: add the settings view to a dashboard created by an older version."""

from __future__ import annotations

from typing import Any

from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
import voluptuous as vol

from .dashboard import async_add_settings_view


class SettingsViewRepairFlow(RepairsFlow):
    """Confirm, then append the view "Einstellungen"."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """First step."""
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Add the view after confirming."""
        if user_input is not None:
            if not await async_add_settings_view(self.hass):
                return self.async_abort(reason="dashboard_missing")
            return self.async_create_entry(data={})
        return self.async_show_form(step_id="confirm", data_schema=vol.Schema({}))


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Fix flow of an issue of the integration."""
    return SettingsViewRepairFlow()
