"""Tests for the config and options flow."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, section

from custom_components.arbeitszeit_steuer.const import (
    CONF_CAR_TRACKER,
    CONF_DAILY_TARGET_HOURS,
    CONF_DASHBOARD_PATH,
    CONF_DISTANCE_KM,
    CONF_LAPTOP_ENTITY,
    CONF_LIST_PRICE,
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


def _defaults(result) -> dict[str, dict[str, object]]:
    """Suggested values of a sectioned form (what the frontend submits)."""
    values: dict[str, dict[str, object]] = {}
    for key, value in result["data_schema"].schema.items():
        assert isinstance(value, section)
        values[str(key)] = {
            str(field): field.description["suggested_value"]
            for field in value.schema.schema
            if field.description and field.description.get("suggested_value") is not None
        }
    return values


async def _open(hass: HomeAssistant, entry, page: str):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": page}
    )


async def test_options_menu_has_five_pages(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Five pages; each has collapsible sections, the first one open."""
    entry = await setup_integration()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["general", "worktime", "detection", "car_tax", "actions"]
    assert result["description_placeholders"] == {
        "settings_url": "/arbeitszeit-steuer/einstellungen"
    }
    expected = {
        "general": ["person", "notifications", "dashboard"],
        "worktime": ["target", "workdays", "absence"],
        "detection": ["laptop", "office", "business_trip"],
        "car_tax": ["car", "travel", "tax"],
        "actions": ["homeoffice", "office", "business_trip"],
    }
    for page, sections in expected.items():
        result = await _open(hass, entry, page)
        assert result["step_id"] == page
        schema = result["data_schema"].schema
        assert [str(k) for k in schema] == sections
        collapsed = [value.options["collapsed"] for value in schema.values()]
        if page == "actions":
            assert all(collapsed)
        else:
            assert collapsed == [False] + [True] * (len(sections) - 1)


async def test_options_sections_are_saved_flat(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """A page saves its fields flat and keeps the others."""
    entry = await setup_integration()
    result = await _open(hass, entry, "detection")
    data = _defaults(result)
    assert data["office"] == {"office_zone": "zone.buero", "office_zone_detection": True}
    data["laptop"][CONF_LAPTOP_ENTITY] = "device_tracker.firmenlaptop"
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_LAPTOP_ENTITY] == "device_tracker.firmenlaptop"
    assert entry.options[CONF_DISTANCE_KM] == 25
    assert "laptop" not in entry.options  # no section keys in the options

    # clearing an optional field removes it
    result = await _open(hass, entry, "detection")
    data = _defaults(result)
    assert data["laptop"][CONF_LAPTOP_ENTITY] == "device_tracker.firmenlaptop"
    del data["laptop"][CONF_LAPTOP_ENTITY]
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    assert CONF_LAPTOP_ENTITY not in entry.options

    result = await _open(hass, entry, "actions")
    data = _defaults(result)
    data["homeoffice"][conf_actions_start(Location.HOMEOFFICE)] = ["light.schreibtisch"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    assert entry.options[conf_actions_start(Location.HOMEOFFICE)] == ["light.schreibtisch"]

    result = await _open(hass, entry, "general")
    data = _defaults(result)
    assert data["dashboard"] == {CONF_DASHBOARD_PATH: "/arbeitszeit-steuer/0"}
    data["notifications"][CONF_NOTIFY_SERVICE] = "notify.mobile_app_iphone"
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    assert entry.options[CONF_NOTIFY_SERVICE] == "notify.mobile_app_iphone"


async def test_options_of_older_versions_stay_valid(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Flat options of 0.1 appear in the new sections (car tracker moved)."""
    entry = await setup_integration(**{CONF_CAR_TRACKER: "device_tracker.skoda"})
    result = await _open(hass, entry, "car_tax")
    data = _defaults(result)
    assert data["car"][CONF_CAR_TRACKER] == "device_tracker.skoda"
    result = await _open(hass, entry, "detection")
    assert CONF_CAR_TRACKER not in _defaults(result)["business_trip"]


async def test_options_worktime(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """The page shows the presence with break and needs a working day."""
    entry = await setup_integration()
    result = await _open(hass, entry, "worktime")
    assert result["description_placeholders"] == {"presence": "8:30"}
    data = _defaults(result)
    data["workdays"][CONF_WORKDAYS] = []
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_workdays"}
    data["workdays"][CONF_WORKDAYS] = ["mon", "tue"]
    data["target"][CONF_DAILY_TARGET_HOURS] = 7.5
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_WORKDAYS] == ["mon", "tue"]
    assert entry.options[CONF_DAILY_TARGET_HOURS] == 7.5


async def test_options_tax_year(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Choosing a year leads to its parameters; car changes are kept."""
    entry = await setup_integration()
    result = await _open(hass, entry, "car_tax")
    data = _defaults(result)
    assert "tax_year" not in data["tax"]
    data["car"][CONF_LIST_PRICE] = 52000
    data["tax"] = {"tax_year": "2026"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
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
        "meal_allowance_partial": 14,
        "meal_allowance_full": 28,
        "meal_min_hours": 8,
        "meal_cut_breakfast_percent": 20,
        "meal_cut_main_percent": 40,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_TAX_OVERRIDES] == {"2026": {"car_months": 10}}
    assert entry.options[CONF_LIST_PRICE] == 52000
    assert "tax_year" not in entry.options
    assert entry.runtime_data.settings.tax_parameters(2026).car_months == 10

    # without a year the page just saves
    result = await _open(hass, entry, "car_tax")
    data = _defaults(result)
    data["car"][CONF_LIST_PRICE] = 53000
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_LIST_PRICE] == 53000
    assert entry.options[CONF_TAX_OVERRIDES] == {"2026": {"car_months": 10}}
