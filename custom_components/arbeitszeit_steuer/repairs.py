"""Repairs: settings view of the dashboard and "Tag prüfen"."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir, selector
import voluptuous as vol

from .const import DOMAIN, Location, Source
from .dashboard import async_add_settings_view
from .day_checks import issue_day, ranges_text, sessions_text
from .logic.time_input import format_hours_de, parse_time_ranges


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


class DayCheckRepairFlow(RepairsFlow):
    """A day to check: confirm it as it is or replace its times."""

    def __init__(self, day: date, placeholders: dict[str, str] | None = None) -> None:
        """Initialise with the placeholders of the issue."""
        self._day = day
        self._issue_placeholders = placeholders or {}

    def _coordinator(self) -> Any:
        entries = self.hass.config_entries.async_loaded_entries(DOMAIN)
        coordinator = entries[0].runtime_data if entries else None
        return coordinator if getattr(coordinator, "day_checks", None) else None

    def _placeholders(self, coordinator: Any) -> dict[str, str]:
        summary = coordinator.ledger.summarize(self._day, coordinator.settings.day_settings)
        return {
            "suggestions": "–",
            **self._issue_placeholders,
            "day": self._day.strftime("%d.%m.%Y"),
            "sessions": sessions_text(summary),
            "hours": format_hours_de(summary.net_minutes),
        }

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Menu: "Stimmt so" or "Zeiten korrigieren"."""
        coordinator = self._coordinator()
        if coordinator is None:
            return self.async_abort(reason="not_loaded")
        return self.async_show_menu(
            step_id="init",
            menu_options=["confirm", "correct"],
            description_placeholders=self._placeholders(coordinator),
        )

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """The day is right as recorded."""
        coordinator = self._coordinator()
        if coordinator is None:
            return self.async_abort(reason="not_loaded")
        await coordinator.day_checks.async_mark_checked(self._day)
        return self.async_create_entry(data={})

    async def async_step_correct(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Replace the sessions of the day."""
        coordinator = self._coordinator()
        if coordinator is None:
            return self.async_abort(reason="not_loaded")
        summary = coordinator.ledger.summarize(self._day, coordinator.settings.day_settings)
        errors: dict[str, str] = {}
        placeholders = {**self._placeholders(coordinator), "error": ""}
        if user_input is not None:
            ranges = parse_time_ranges(user_input.get("ranges"))
            if ranges is None:
                errors["ranges"] = "invalid_ranges"
            else:
                try:
                    await coordinator.async_replace_day(
                        self._day,
                        ranges,
                        Location(user_input["location"]),
                        Source.CORRECTION,
                        user_input.get("reason") or None,
                    )
                except HomeAssistantError as err:
                    errors["base"] = "correction_failed"
                    placeholders["error"] = str(err)
                else:
                    await coordinator.day_checks.async_mark_checked(self._day)
                    return self.async_create_entry(data={})
        location = (
            summary.sessions[0].location.value if summary.sessions else Location.HOMEOFFICE.value
        )
        defaults = user_input or {"ranges": ranges_text(summary), "location": location}
        schema = vol.Schema(
            {
                vol.Required("ranges", default=defaults.get("ranges", "")): str,
                vol.Required("location", default=defaults["location"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[loc.value for loc in Location],
                        translation_key="location",
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional("reason"): str,
            }
        )
        return self.async_show_form(
            step_id="correct",
            data_schema=schema,
            errors=errors,
            description_placeholders=placeholders,
        )


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Fix flow of an issue of the integration."""
    if (day := issue_day(issue_id)) is not None:
        issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
        placeholders = dict(issue.translation_placeholders or {}) if issue else {}
        return DayCheckRepairFlow(day, placeholders)
    return SettingsViewRepairFlow()
