"""Sensor platform for BMW CarData with hardcoded descriptors."""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import BMWCarDataCoordinator
from .helpers import mask
from .descriptors import (
    DESCRIPTOR_MAP,
    DescriptorMeta,
    descriptor_to_key,
)

_LOGGER = logging.getLogger(__name__)

SIGNAL_NEW_DESCRIPTORS = f"{DOMAIN}_new_descriptors"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensors - only known descriptors from DESCRIPTOR_MAP."""
    coordinator: BMWCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]

    created_entities: set[str] = set()

    # On startup, restore entities that previously existed in the entity registry.
    # This way, RestoreEntity can load their last known state, and they show
    # the previous value until BMW sends fresh data via MQTT.
    from homeassistant.helpers import entity_registry as er

    entity_registry = er.async_get(hass)
    existing_entries = er.async_entries_for_config_entry(
        entity_registry, entry.entry_id
    )

    @callback
    def _add_new_entities() -> None:
        """Add sensors when new descriptors are seen.

        Creates entities for:
        1. Descriptors that are in DESCRIPTOR_MAP and currently have data
        2. Descriptors that previously existed (from entity registry)
           so RestoreEntity can show the last known value
        """
        new_entities = []

        # Build set of descriptors we should create entities for
        descriptors_to_create: dict[str, str] = {}  # entity_id -> descriptor

        # 1. Descriptors with current data
        for vin in coordinator.vins:
            vehicle_data = coordinator.vehicle_data.get(vin, {})
            for descriptor in vehicle_data.keys():
                entity_id = f"{vin}|{descriptor}"
                descriptors_to_create[entity_id] = descriptor

        # 2. Descriptors from entity registry (previously created entities)
        # This ensures we restore values even if BMW hasn't sent fresh data yet
        for reg_entry in existing_entries:
            if reg_entry.platform != DOMAIN:
                continue
            if reg_entry.domain != "sensor":
                continue
            # unique_id format: "{vin}_{descriptor_key}"
            unique_id = reg_entry.unique_id
            for vin in coordinator.vins:
                prefix = f"{vin}_"
                if not unique_id.startswith(prefix):
                    continue
                descriptor_key = unique_id[len(prefix):]
                # Find the descriptor that matches this key
                for descriptor in DESCRIPTOR_MAP:
                    if descriptor_to_key(descriptor) == descriptor_key:
                        entity_id = f"{vin}|{descriptor}"
                        if entity_id not in descriptors_to_create:
                            descriptors_to_create[entity_id] = descriptor
                        break

        # Create entities
        for entity_id, descriptor in descriptors_to_create.items():
            if entity_id in created_entities:
                continue

            meta = DESCRIPTOR_MAP.get(descriptor)
            if meta is None:
                continue

            # Only sensors here (binary_sensor handled elsewhere, hidden = skip)
            if meta.entity_type != "sensor":
                created_entities.add(entity_id)
                continue

            # Extract VIN from entity_id
            vin = entity_id.split("|", 1)[0]

            _LOGGER.debug(
                "Creating sensor for VIN=%s descriptor=%s name=%s",
                mask(vin),
                descriptor,
                meta.name,
            )

            new_entities.append(
                BMWSensor(coordinator, vin, descriptor, meta)
            )
            created_entities.add(entity_id)

        if new_entities:
            _LOGGER.info("✓ Adding %d sensors", len(new_entities))
            async_add_entities(new_entities)

    # Initial check
    _add_new_entities()

    # Listen for new descriptors
    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_NEW_DESCRIPTORS,
            _add_new_entities,
        )
    )


_UNIT_FACTORS: dict[tuple[str, str], float] = {
    ("w", "kw"): 0.001,
}


def _to_number(value: str) -> int | float | str:
    """Turn numeric text into a number; anything else is returned unchanged."""
    text = value.strip()
    try:
        return int(text)
    except ValueError:
        pass
    try:
        number = float(text)
    except ValueError:
        return value
    return number if number == number and abs(number) != float("inf") else value


def _to_datetime(value: Any) -> datetime | None:
    """Convert what BMW sends (ISO text or epoch) into an aware datetime."""
    if isinstance(value, datetime):
        result: datetime | None = value
    elif isinstance(value, bool) or isinstance(value, date):
        return None
    elif isinstance(value, (int, float)):
        try:
            # epoch in seconds, or in milliseconds
            result = dt_util.utc_from_timestamp(value / 1000 if value > 1e11 else value)
        except (OverflowError, OSError, ValueError):
            return None
    elif isinstance(value, str):
        result = dt_util.parse_datetime(value)
    else:
        return None
    if result is None:
        return None
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result


class BMWSensor(RestoreSensor, SensorEntity):
    """BMW sensor with explicit type from DESCRIPTOR_MAP and state restoration.

    Inherits from RestoreSensor so the last known native_value is restored
    on Home Assistant startup AND persists between updates when BMW
    doesn't send fresh data for a while.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BMWCarDataCoordinator,
        vin: str,
        descriptor: str,
        meta: DescriptorMeta,
    ) -> None:
        """Initialize sensor."""
        self.coordinator = coordinator
        self.vin = vin
        self.descriptor = descriptor
        self.meta = meta

        # Build unique ID from VIN + descriptor key
        key = descriptor_to_key(descriptor)
        self._attr_unique_id = f"{vin}_{key}"

        # Set attributes from metadata
        self._attr_name = meta.name

        # Only set numeric attributes if value is actually numeric
        if meta.numeric:
            if meta.device_class:
                self._attr_device_class = meta.device_class
            if meta.state_class:
                self._attr_state_class = meta.state_class
            if meta.unit:
                self._attr_native_unit_of_measurement = meta.unit
        else:
            # Non-numeric: only icon, no device/state class
            pass

        if meta.icon:
            self._attr_icon = meta.icon

        self._attr_device_info = self._build_device_info()

    def _build_device_info(self) -> DeviceInfo:
        """Build device info."""
        return self.coordinator.device_info(self.vin)

    async def async_added_to_hass(self) -> None:
        """Subscribe to updates and restore last known value."""
        await super().async_added_to_hass()

        # Restore last known native_value from before HA restart
        # AND warm up coordinator cache so subsequent native_value calls work
        last_sensor_data = await self.async_get_last_sensor_data()
        if last_sensor_data is not None and last_sensor_data.native_value is not None:
            _LOGGER.debug(
                "Restored value for %s: %s",
                self.descriptor,
                last_sensor_data.native_value,
            )
            # Seed the coordinator cache with the restored value so that
            # native_value returns it until BMW sends fresh data
            self.coordinator.seed_value(
                self.vin,
                self.descriptor,
                last_sensor_data.native_value,
            )

        @callback
        def _handle_signal(*args, **kwargs) -> None:
            """Handle update signal."""
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_update_{self.vin}",
                _handle_signal,
            )
        )

    @property
    def native_value(self) -> Any:
        """Return the sensor value (last known if no fresh data)."""
        value = self.coordinator.get_value(self.vin, self.descriptor)

        if value is None:
            return None

        # Lists and objects cannot be a state; show how many entries there are
        if isinstance(value, (list, dict)):
            return len(value)

        # HA accepts only datetime objects for timestamp sensors
        if self.meta.numeric and self.meta.device_class == SensorDeviceClass.TIMESTAMP:
            return _to_datetime(value)

        # The REST API delivers every value as text
        if self.meta.numeric and isinstance(value, str):
            value = _to_number(value)
            if isinstance(value, str) and (self.meta.unit or self.meta.device_class):
                return None   # "INVALID", "-NA-" ... on a numeric sensor

        # Convert to the sensor's unit (kPa -> bar, W -> kW). A restored
        # value is already converted.
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and not self.coordinator.is_seeded(self.vin, self.descriptor)
        ):
            factor = self._factor()
            if factor != 1:
                value = round(value * factor, 3)

        if isinstance(value, str) and len(value) > 255:
            value = value[:252] + "..."   # HA limit for a state

        return value

    def _factor(self) -> float:
        """Factor from the unit BMW sends to the unit of this sensor."""
        if self.meta.value_multiplier is not None:
            return self.meta.value_multiplier
        if self.meta.source_unit is None:
            return 1
        sent = self.coordinator.get_unit(self.vin, self.descriptor) or self.meta.source_unit
        return _UNIT_FACTORS.get((str(sent).strip().lower(), str(self.meta.unit).lower()), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes."""
        attrs: dict[str, Any] = {"descriptor": self.descriptor}

        timestamp = self.coordinator.get_timestamp(self.vin, self.descriptor)
        if timestamp:
            attrs["last_updated"] = timestamp

        unit = self.coordinator.get_unit(self.vin, self.descriptor)
        if unit:
            attrs["bmw_unit"] = unit

        return attrs

    # Note: We intentionally do NOT define `available` property.
    # This means the entity is ALWAYS available, and HA will keep the
    # last known native_value when BMW doesn't send updates.
    # This matches user expectation: "show last known value, not unknown".
