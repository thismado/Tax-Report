"""Tests for the setting entities and applying options without a reload."""

from __future__ import annotations

from homeassistant.const import STATE_OFF, STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.arbeitszeit_steuer.const import (
    CONF_BREAK_AUTO,
    CONF_DAILY_TARGET_HOURS,
    CONF_DISTANCE_KM,
    CONF_EVENING_ENABLED,
    CONF_EVENING_TIME,
    CONF_REMINDER_TIME,
    CONF_WORKDAYS,
    DOMAIN,
    Location,
)

from .conftest import SetupIntegration


def _eid(hass: HomeAssistant, platform: str, key: str) -> str:
    registry = er.async_get(hass)
    for entry in registry.entities.values():
        if (
            entry.platform == DOMAIN
            and entry.unique_id.endswith(f"_{key}")
            and entry.domain == platform
        ):
            return entry.entity_id
    raise AssertionError(f"{platform} {key} not found")


async def test_setting_entities(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """All setting entities exist as configuration entities with German names."""
    await setup_integration()
    registry = er.async_get(hass)
    keys = {
        "number": ["daily_target_hours"],
        "time": ["reminder_time", "evening_time"],
        "switch": [
            "break_auto",
            "evening_enabled",
            *(f"workday_{d}" for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")),
        ],
    }
    for platform, platform_keys in keys.items():
        for key in platform_keys:
            entity = registry.async_get(_eid(hass, platform, key))
            assert entity.entity_category is EntityCategory.CONFIG
            assert entity.translation_key == key
    assert hass.states.get(_eid(hass, "number", "daily_target_hours")).state == "8.0"
    assert hass.states.get(_eid(hass, "time", "evening_time")).state == "21:00:00"
    assert hass.states.get(_eid(hass, "switch", "workday_mon")).state == STATE_ON
    assert hass.states.get(_eid(hass, "switch", "workday_sat")).state == STATE_OFF
    state = hass.states.get(_eid(hass, "switch", "workday_mon"))
    assert state.attributes["friendly_name"] == "Working time Working day Monday"


async def test_target_number_applies_live(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """The daily target is stored in the options and applied without a reload."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.OFFICE)
    target = _eid(hass, "sensor", "target_reached")
    assert hass.states.get(target).state == "2026-03-02T15:30:00+00:00"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, "number", "daily_target_hours"), "value": 6.5},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_DAILY_TARGET_HOURS] == 6.5
    assert entry.runtime_data is coordinator  # no reload
    assert hass.states.get(_eid(hass, "number", "daily_target_hours")).state == "6.5"
    # 6.5 h + 30 min break from 08:00
    assert hass.states.get(target).state == "2026-03-02T14:00:00+00:00"


async def test_workday_switches(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Working days follow the switches; the last one cannot be switched off."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00", workdays=["mon", "tue"])
    coordinator = entry.runtime_data
    today = _eid(hass, "binary_sensor", "workday_today")
    assert hass.states.get(today).state == STATE_ON

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": _eid(hass, "switch", "workday_fri")}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _eid(hass, "switch", "workday_mon")}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_WORKDAYS] == ["tue", "fri"]
    assert entry.runtime_data is coordinator
    assert hass.states.get(today).state == STATE_OFF
    assert hass.states.get(_eid(hass, "switch", "workday_fri")).state == STATE_ON

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _eid(hass, "switch", "workday_tue")}, blocking=True
    )
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": _eid(hass, "switch", "workday_fri")}, blocking=True
        )
    assert err.value.translation_key == "no_workdays"
    await hass.async_block_till_done()
    assert entry.options[CONF_WORKDAYS] == ["fri"]


async def test_setting_switches_and_times(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Yes/no options and times are stored like the options dialog does."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _eid(hass, "switch", "break_auto")}, blocking=True
    )
    await hass.services.async_call(
        "time",
        "set_value",
        {"entity_id": _eid(hass, "time", "reminder_time"), "time": "19:45"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_BREAK_AUTO] is False
    assert entry.options[CONF_REMINDER_TIME] == "19:45:00"
    assert coordinator.settings.break_rule.enabled is False
    assert entry.runtime_data is coordinator
    assert hass.states.get(_eid(hass, "switch", "break_auto")).state == STATE_OFF
    assert hass.states.get(_eid(hass, "time", "reminder_time")).state == "19:45:00"


async def test_evening_check_is_rescheduled(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """A new evening time or switching it off moves the timer without a reload."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    assistant = coordinator.assistant
    first = assistant._evening_unsub
    assert first is not None

    await hass.services.async_call(
        "time",
        "set_value",
        {"entity_id": _eid(hass, "time", "evening_time"), "time": "18:30:00"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_EVENING_TIME] == "18:30:00"
    assert entry.runtime_data is coordinator
    assert assistant._evening_unsub not in (None, first)

    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": _eid(hass, "switch", "evening_enabled")},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_EVENING_ENABLED] is False
    assert assistant._evening_unsub is None


async def test_other_options_reload(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Options without a setting entity still reload the integration."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_DAILY_TARGET_HOURS: 7}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data is coordinator
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_DISTANCE_KM: 30, CONF_DAILY_TARGET_HOURS: 6}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data is not coordinator
    assert entry.runtime_data.settings.target_minutes == 360
