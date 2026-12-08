"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ArbeitszeitCoordinator

DEVICE_WORK = "work"
DEVICE_TAX_CURRENT = "tax_current"
DEVICE_TAX_PREVIOUS = "tax_previous"


class ArbeitszeitEntity(CoordinatorEntity[ArbeitszeitCoordinator]):
    """Entity of one of the three devices."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ArbeitszeitCoordinator, device: str, key: str) -> None:
        """Initialise."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = (
            f"{entry_id}_{key}" if device == DEVICE_WORK else f"{entry_id}_{device}_{key}"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{device}")},
            translation_key=device,
            entry_type=DeviceEntryType.SERVICE,
            manufacturer="Arbeitszeit & Steuer",
        )
