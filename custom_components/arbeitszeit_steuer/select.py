"""Selects: work location and today's day type."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .companion import today_mode
from .const import TODAY_MODES, DayType, Location, Source
from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .entity import DEVICE_WORK, ArbeitszeitEntity

PARALLEL_UPDATES = 0

DAY_TYPE_AUTO = "automatic"


class LocationSelect(ArbeitszeitEntity, SelectEntity):
    """Location of the running session or the one used for the next start."""

    _attr_options = [loc.value for loc in Location]

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "work_location")

    @property
    def current_option(self) -> str:
        """Location."""
        return self.coordinator.preferred_location.value

    async def async_select_option(self, option: str) -> None:
        """Change the location (a running session is switched)."""
        await self.coordinator.async_select_location(Location(option), Source.UI)


class DayTypeSelect(ArbeitszeitEntity, SelectEntity):
    """Today's day type; choosing a type sets it manually."""

    _attr_options = [DAY_TYPE_AUTO, *(dt.value for dt in DayType)]

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "day_type_today")

    @property
    def current_option(self) -> str:
        """Effective day type of today."""
        return self.coordinator.data.today.day_type.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Manual choice."""
        manual = self.coordinator.data.today.manual_day_type
        return {"gesetzt": manual.value if manual else DAY_TYPE_AUTO}

    async def async_select_option(self, option: str) -> None:
        """Set today's day type (``automatic`` resets the manual choice)."""
        day_type = None if option == DAY_TYPE_AUTO else DayType(option)
        await self.coordinator.async_set_day_type(
            self.coordinator.today(), day_type, source=Source.UI
        )


class TodaySelect(ArbeitszeitEntity, SelectEntity):
    """One choice for today: location, not clocked in, vacation, sick or free."""

    _attr_options = list(TODAY_MODES)

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "today_mode")

    @property
    def current_option(self) -> str:
        """Running location, absence, free day or not clocked in."""
        return today_mode(self.coordinator.data)

    async def async_select_option(self, option: str) -> None:
        """Start, switch or stop the session, or set an absence."""
        await self.coordinator.async_set_today(option, Source.UI)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    coordinator = entry.runtime_data
    async_add_entities(
        [TodaySelect(coordinator), LocationSelect(coordinator), DayTypeSelect(coordinator)]
    )
