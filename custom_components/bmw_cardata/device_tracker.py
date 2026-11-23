"""Device tracker platform for BMW CarData (GPS location)."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DESCRIPTOR_GPS_LATITUDE,
    DESCRIPTOR_GPS_LONGITUDE,
    DESCRIPTOR_HEADING,
    DOMAIN,
)
from .coordinator import BMWCarDataCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up device trackers."""
    coordinator: BMWCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities = []
    for vin in coordinator.vins:
        entities.append(BMWDeviceTracker(coordinator, vin))

    async_add_entities(entities)


class BMWDeviceTracker(TrackerEntity):
    """BMW vehicle GPS tracker."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Location"
    _attr_icon = "mdi:car"

    def __init__(
        self,
        coordinator: BMWCarDataCoordinator,
        vin: str,
    ) -> None:
        """Initialize."""
        self.coordinator = coordinator
        self.vin = vin
        self._attr_unique_id = f"{vin}_location"
        self._attr_device_info = self._build_device_info()

    def _build_device_info(self) -> DeviceInfo:
        """Build device info."""
        info = self.coordinator.vehicle_info.get(self.vin, {})
        model = info.get("model", "Unknown Model")
        brand = info.get("brand", "BMW")

        return DeviceInfo(
            identifiers={(DOMAIN, self.vin)},
            name=f"{brand} {model}",
            manufacturer=brand,
            model=model,
            serial_number=self.vin,
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to updates."""
        await super().async_added_to_hass()

        @callback
        def _handle_signal(*args, **kwargs) -> None:
            """Handle update signal - accepts any args."""
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_update_{self.vin}",
                _handle_signal,
            )
        )

    @property
    def source_type(self) -> SourceType:
        """Return the source type."""
        return SourceType.GPS

    @property
    def latitude(self) -> float | None:
        """Return latitude."""
        value = self.coordinator.get_value(self.vin, DESCRIPTOR_GPS_LATITUDE)
        if value is not None:
            try:
                return float(value)
            except (ValueError, TypeError):
                return None
        return None

    @property
    def longitude(self) -> float | None:
        """Return longitude."""
        value = self.coordinator.get_value(self.vin, DESCRIPTOR_GPS_LONGITUDE)
        if value is not None:
            try:
                return float(value)
            except (ValueError, TypeError):
                return None
        return None

    @property
    def location_accuracy(self) -> int:
        """Return GPS accuracy (BMW doesn't provide this)."""
        return 10

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes."""
        attrs: dict[str, Any] = {}

        heading = self.coordinator.get_value(self.vin, DESCRIPTOR_HEADING)
        if heading is not None:
            attrs["heading"] = heading

        timestamp = self.coordinator.get_timestamp(self.vin, DESCRIPTOR_GPS_LATITUDE)
        if timestamp:
            attrs["last_updated"] = timestamp

        attrs["vin"] = self.vin

        return attrs

    # Note: No `available` property - keep last known location.
