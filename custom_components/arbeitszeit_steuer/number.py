"""Number: the daily target, a setting stored in the options."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_DAILY_TARGET_HOURS
from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .entity import DEVICE_WORK, ArbeitszeitEntity

PARALLEL_UPDATES = 0


class TargetHoursNumber(ArbeitszeitEntity, NumberEntity):
    """Target hours per working day."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 12
    _attr_native_step = 0.25
    _attr_native_unit_of_measurement = UnitOfTime.HOURS

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, CONF_DAILY_TARGET_HOURS)

    @property
    def native_value(self) -> float:
        """Current target in hours."""
        return round(self.coordinator.settings.target_minutes / 60, 2)

    async def async_set_native_value(self, value: float) -> None:
        """Store the new target (applied without a reload)."""
        self.coordinator.async_set_options({CONF_DAILY_TARGET_HOURS: float(value)})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    async_add_entities([TargetHoursNumber(entry.runtime_data)])
