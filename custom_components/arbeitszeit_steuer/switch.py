"""Switches: "Arbeit aktiv", one switch per location for Apple Home, settings.

The location switches are meant to be exposed through the HomeKit Bridge.
Shortcuts automations (arrive/leave) switch them; Home Assistant stamps
directly and sends a feedback notification with a link to the dashboard.

The setting switches (working days, break deduction, evening check) are
stored in the options and applied without a reload.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_BREAK_AUTO,
    CONF_EVENING_ENABLED,
    CONF_WORKDAYS,
    DOMAIN,
    WEEKDAYS,
    Location,
    Source,
)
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


class SettingSwitch(ArbeitszeitEntity, SwitchEntity):
    """A yes/no option."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: ArbeitszeitCoordinator, key: str) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, key)
        self._key = key

    @property
    def is_on(self) -> bool:
        """Option is on."""
        return bool(self.coordinator.settings.options.get(self._key))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the option on."""
        self.coordinator.async_set_options({self._key: True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the option off."""
        self.coordinator.async_set_options({self._key: False})


class WorkdaySwitch(ArbeitszeitEntity, SwitchEntity):
    """One weekday of the working days."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: ArbeitszeitCoordinator, weekday: str) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, f"workday_{weekday}")
        self._weekday = weekday

    def _workdays(self) -> list[str]:
        return [
            d for d in self.coordinator.settings.options.get(CONF_WORKDAYS) or [] if d in WEEKDAYS
        ]

    @property
    def is_on(self) -> bool:
        """This weekday is a working day."""
        return self._weekday in self._workdays()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Make it a working day."""
        days = {*self._workdays(), self._weekday}
        self.coordinator.async_set_options({CONF_WORKDAYS: [d for d in WEEKDAYS if d in days]})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Make it a free day (at least one working day stays)."""
        days = [d for d in self._workdays() if d != self._weekday]
        if not days:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_workdays")
        self.coordinator.async_set_options({CONF_WORKDAYS: days})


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
            *(WorkdaySwitch(coordinator, weekday) for weekday in WEEKDAYS),
            SettingSwitch(coordinator, CONF_BREAK_AUTO),
            SettingSwitch(coordinator, CONF_EVENING_ENABLED),
        ]
    )
