"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.arbeitszeit_steuer.const import (
    CONF_DISTANCE_KM,
    CONF_OFFICE_ZONE,
    CONF_PERSON,
    DOMAIN,
)

BASE_OPTIONS: dict[str, Any] = {
    CONF_PERSON: "person.mado",
    CONF_OFFICE_ZONE: "zone.buero",
    CONF_DISTANCE_KM: 25,
}

type SetupIntegration = Callable[..., Coroutine[Any, Any, MockConfigEntry]]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading of custom integrations in all tests."""
    return


@pytest.fixture
async def berlin(hass: HomeAssistant) -> None:
    """Use the time zone of the user."""
    await hass.config.async_set_time_zone("Europe/Berlin")


@pytest.fixture
def setup_integration(
    hass: HomeAssistant, berlin: None, freezer: FrozenDateTimeFactory
) -> SetupIntegration:
    """Set up the integration at a given local time with options."""

    async def _setup(at: str = "2026-03-02T08:00:00+01:00", **options: Any) -> MockConfigEntry:
        freezer.move_to(at)
        entry = MockConfigEntry(
            domain=DOMAIN, title="Arbeitszeit", options={**BASE_OPTIONS, **options}
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    return _setup
