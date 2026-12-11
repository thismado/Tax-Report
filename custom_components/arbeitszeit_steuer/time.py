"""Times: reminder and evening check, settings stored in the options."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_EVENING_TIME, CONF_REMINDER_TIME, DEFAULT_OPTIONS
from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .entity import DEVICE_WORK, ArbeitszeitEntity
from .settings import parse_clock

PARALLEL_UPDATES = 0


class SettingTime(ArbeitszeitEntity, TimeEntity):
    """A time of day from the options."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: ArbeitszeitCoordinator, key: str) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, key)
        self._key = key

    @property
    def native_value(self) -> time:
        """Configured time."""
        fallback = parse_clock(DEFAULT_OPTIONS[self._key], time(20, 0))
        return parse_clock(self.coordinator.settings.get(self._key), fallback)

    async def async_set_value(self, value: time) -> None:
        """Store the new time (same format as the time selector)."""
        self.coordinator.async_set_options({self._key: value.strftime("%H:%M:00")})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the times."""
    coordinator = entry.runtime_data
    async_add_entities(
        [SettingTime(coordinator, CONF_REMINDER_TIME), SettingTime(coordinator, CONF_EVENING_TIME)]
    )
