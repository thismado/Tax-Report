"""Switches: "Arbeit aktiv" and one switch per location for Apple Home.

The location switches are meant to be exposed through the HomeKit Bridge.
Shortcuts automations (arrive/leave) switch them; Home Assistant stamps
directly and sends a feedback notification with a link to the dashboard.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import Location, Source
from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .entity import DEVICE_WORK, ArbeitszeitEntity

PARALLEL_UPDATES = 0


class WorkActiveSwitch(ArbeitszeitEntity, SwitchEntity):
    """Clock in (at the selected location) and out."""

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "work_active")

    @property
    def is_on(self) -> bool:
        """Clocked in."""
        return self.coordinator.data.open_session is not None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Clock in at the selected location."""
        await self.coordinator.async_start(self.coordinator.preferred_location, source=Source.UI)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Clock out."""
        if self.coordinator.open_session is not None:
            await self.coordinator.async_stop(source=Source.UI)


class AppleHomeSwitch(ArbeitszeitEntity, SwitchEntity):
    """Location switch for Apple Home (stamps directly, with feedback)."""

    def __init__(self, coordinator: ArbeitszeitCoordinator, location: Location) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, f"apple_home_{location.value}")
        self._location = location

    @property
    def is_on(self) -> bool:
        """Clocked in at this location."""
        session = self.coordinator.data.open_session
        return session is not None and session.location == self._location

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Clock in here (a running session elsewhere is ended)."""
        await self.coordinator.async_apple_home(self._location, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Clock out if the session runs here."""
        await self.coordinator.async_apple_home(self._location, False)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            WorkActiveSwitch(coordinator),
            *(AppleHomeSwitch(coordinator, location) for location in Location),
        ]
    )
