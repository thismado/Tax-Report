"""Arbeitszeit & Steuer: time tracking and tax evaluation for Home Assistant.

The tax evaluation is an aid for the tax return and does not replace tax
advice. The integration is not a logbook for the company car.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .assistant import SuggestionAssistant
from .cards import async_reload_notice, async_setup_cards
from .const import DOMAIN, LIVE_KEYS, SIGNAL_SETTINGS
from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .dashboard import async_check_settings_view, async_ensure_dashboard
from .day_checks import DayChecks, async_remove_issues
from .detectors import Detectors
from .places import TripPlaces
from .services import async_setup_services
from .settings_page import async_setup_settings_websocket
from .trips import TripTracker
from .websocket import async_setup_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services, the cards and their WebSocket commands."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    async_setup_settings_websocket(hass)
    await async_setup_cards(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ArbeitszeitConfigEntry) -> bool:
    """Set up from a config entry."""
    coordinator = ArbeitszeitCoordinator(hass, entry)
    await coordinator.async_initialize()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    assistant = SuggestionAssistant(hass, coordinator)
    coordinator.assistant = assistant
    await assistant.async_setup()
    trips = TripTracker(hass, coordinator, assistant)
    coordinator.trips = trips
    await trips.async_setup()
    places = TripPlaces(hass, coordinator, assistant)
    coordinator.places = places
    await places.async_setup()
    await Detectors(hass, coordinator, assistant, trips).async_setup()
    day_checks = DayChecks(hass, coordinator, assistant)
    coordinator.day_checks = day_checks
    await day_checks.async_setup()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    # first setup: create the dashboard once; afterwards it belongs to the user
    state = coordinator.storage.state
    dashboard_created = await async_ensure_dashboard(hass, state)
    if async_reload_notice(hass, state) or dashboard_created:
        await coordinator.storage.async_save_state()
    await async_check_settings_view(hass, coordinator.storage.state)

    @callback
    def _push_settings() -> None:
        # Open settings cards get the new state; before the entry counts as
        # loaded, there is nothing to read
        if entry.state is ConfigEntryState.LOADED:
            async_dispatcher_send(hass, SIGNAL_SETTINGS)

    entry.async_on_unload(entry.async_on_state_change(_push_settings))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ArbeitszeitConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ArbeitszeitConfigEntry) -> None:
    """Removed: its repair issues go too (the journal files stay)."""
    async_remove_issues(hass)


async def _async_update_listener(hass: HomeAssistant, entry: ArbeitszeitConfigEntry) -> None:
    """Apply changed options: settings with an entity live, everything else by a reload."""
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None:
        # A reload is already running (two quick changes); it reads the new options
        return
    changed = coordinator.option_changes()
    if changed is not None and changed <= LIVE_KEYS:
        if changed:
            coordinator.async_reconfigure()
            async_dispatcher_send(hass, SIGNAL_SETTINGS)
        return
    await hass.config_entries.async_reload(entry.entry_id)
