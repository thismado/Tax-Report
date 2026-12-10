"""Binary sensors: working day today and forgotten clock-out."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .entity import DEVICE_WORK, ArbeitszeitEntity

PARALLEL_UPDATES = 0


class WorkdayTodaySensor(ArbeitszeitEntity, BinarySensorEntity):
    """On if today is a working day (no suggestions on free days)."""

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "workday_today")

    @property
    def is_on(self) -> bool:
        """Working day."""
        return self.coordinator.data.status.is_workday

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why (not)."""
        status = self.coordinator.data.status
        return {
            "grund": status.reason,
            "feiertag": status.holiday,
            "abwesenheit": status.absence.value if status.absence else None,
            "tagestyp": self.coordinator.data.today.day_type.value,
        }


class ForgottenSensor(ArbeitszeitEntity, BinarySensorEntity):
    """On if a session is still running at the reminder time or for too long."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "forgotten")

    @property
    def is_on(self) -> bool:
        """Forgotten to clock out."""
        return self.coordinator.data.forgotten

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Running session."""
        session = self.coordinator.data.open_session
        if session is None:
            return {}
        return {
            "seit": dt_util.as_local(session.start).isoformat(),
            "ort": session.location.value,
        }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities([WorkdayTodaySensor(coordinator), ForgottenSensor(coordinator)])
