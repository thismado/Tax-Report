"""Tests for the config and options flow."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.arbeitszeit_steuer.const import (
    CONF_DAILY_TARGET_HOURS,
    CONF_DISTANCE_KM,
    CONF_LAPTOP_ENTITY,
    CONF_NOTIFY_SERVICE,
    CONF_TAX_OVERRIDES,
    CONF_WORKDAYS,
    DOMAIN,
    Location,
    conf_actions_start,
)

from .conftest import SetupIntegration


async def test_config_flow_three_steps(hass: HomeAssistant, berlin) -> None:
    """Person, notifications and working days; everything goes into the options."""
    hass.services.async_register("notify", "mobile_app_iphone", lambda call: None)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"person": "person.mado", "office_zone": "zone.buero", CONF_DISTANCE_KM: 25.0},
    )
    assert result["step_id"] == "notifications"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICE: "notify.mobile_app_iphone",
            "reminder_time": "20:00:00",
            "forgotten_hours": 10,
            "suggestion_reminder_minutes": 30.0,
            "evening_time": "21:00:00",
            "evening_enabled": True,
        },
    )
    assert result["step_id"] == "workday"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_WORKDAYS: []})
    assert result["errors"] == {CONF_WORKDAYS: "no_workdays"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_WORKDAYS: ["mon", "tue", "wed", "thu"], "holiday_calendar": "calendar.feiertage"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data == {}
    assert entry.options[CONF_DISTANCE_KM] == 25
    assert isinstance(entry.options[CONF_DISTANCE_KM], int)
    assert entry.options[CONF_NOTIFY_SERVICE] == "notify.mobile_app_iphone"
    assert entry.options[CONF_WORKDAYS] == ["mon", "tue", "wed", "thu"]
    assert entry.options[CONF_DAILY_TARGET_HOURS] == 8.0  # default kept


async def test_single_instance(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Only one entry is allowed."""
    await setup_integration()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_options_menu_and_pages(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Each page saves its fields and keeps the others."""
    entry = await setup_integration()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert "tax" in result["menu_options"]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "laptop"}
    )
    assert result["step_id"] == "laptop"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_LAPTOP_ENTITY: "device_tracker.firmenlaptop",
            "laptop_online_minutes": 2,
            "laptop_offline_minutes": 10,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_LAPTOP_ENTITY] == "device_tracker.firmenlaptop"
    assert entry.options[CONF_DISTANCE_KM] == 25

    # clearing an optional field removes it
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "laptop"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"laptop_online_minutes": 2, "laptop_offline_minutes": 10}
    )
    await hass.async_block_till_done()
    assert CONF_LAPTOP_ENTITY not in entry.options

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "actions"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {conf_actions_start(Location.HOMEOFFICE): ["light.schreibtisch"]}
    )
    await hass.async_block_till_done()
    assert entry.options[conf_actions_start(Location.HOMEOFFICE)] == ["light.schreibtisch"]


async def test_options_worktime_placeholder(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """The worktime page shows the presence with break."""
    entry = await setup_integration()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "worktime"}
    )
    assert result["description_placeholders"] == {"presence": "8:30"}


async def test_options_tax_year(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Only values differing from the defaults are stored per year."""
    entry = await setup_integration()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "tax"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"tax_year": "2026"}
    )
    assert result["step_id"] == "tax_year"
    assert result["description_placeholders"] == {"year": "2026"}
    values = {
        "home_office_rate": 6.0,
        "home_office_max_days": 210,
        "commute_rate_first_20_km": 0.38,
        "commute_rate_from_21_km": 0.38,
        "flat_rate_percent": 0.03,
        "single_trip_percent": 0.002,
        "single_trip_max_trips": 180,
        "car_months": 10,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_TAX_OVERRIDES] == {"2026": {"car_months": 10}}
    assert entry.runtime_data.settings.tax_parameters(2026).car_months == 10
