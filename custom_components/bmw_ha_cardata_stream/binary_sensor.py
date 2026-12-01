"""Binary sensor platform for BMW CarData with hardcoded descriptors."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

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

_TRUE_TEXTS = frozenset(
    {"true", "1", "asn_istrue", "direct_chg_once_active", "ac_limit_active",
     "wahr", "open", "active", "yes", "on", "moving", "running", "chosen"}
)
_FALSE_TEXTS = frozenset(
    {"false", "0", "asn_isfalse", "falsch", "closed", "inactive", "no", "off",
     "notchosen", "no_action"}
)


def _text_state(value: str) -> bool | None:
    """Interpret a text BMW sends for a true/false value."""
    text = value.strip().lower()
    if text in _TRUE_TEXTS:
        return True
    if text in _FALSE_TEXTS:
        return False
    for ending, state in (
        ("_not_active", False), ("_inactive", False), ("_active", True),
        ("_unlocked", False), ("_locked", True),
    ):
        if text.endswith(ending):
            return state
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensors - only known descriptors from DESCRIPTOR_MAP."""
    coordinator: BMWCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]

    created_entities: set[str] = set()

    # Restore previously-created entities from registry
    from homeassistant.helpers import entity_registry as er

    entity_registry = er.async_get(hass)
    existing_entries = er.async_entries_for_config_entry(
        entity_registry, entry.entry_id
    )

    @callback
    def _add_new_entities() -> None:
        """Add binary sensors only for known descriptors."""
        new_entities = []

        descriptors_to_create: dict[str, str] = {}

        # 1. Descriptors with current data
        for vin in coordinator.vins:
            vehicle_data = coordinator.vehicle_data.get(vin, {})
            for descriptor in vehicle_data.keys():
                entity_id = f"{vin}|{descriptor}"
                descriptors_to_create[entity_id] = descriptor

        # 2. Descriptors from entity registry (previously created)
        for reg_entry in existing_entries:
            if reg_entry.platform != DOMAIN:
                continue
            if reg_entry.domain != "binary_sensor":
                continue
            unique_id = reg_entry.unique_id
            for vin in coordinator.vins:
                prefix = f"{vin}_"
                if not unique_id.startswith(prefix):
                    continue
                descriptor_key = unique_id[len(prefix):]
                for descriptor in DESCRIPTOR_MAP:
                    if descriptor_to_key(descriptor) == descriptor_key:
                        entity_id = f"{vin}|{descriptor}"
                        if entity_id not in descriptors_to_create:
                            descriptors_to_create[entity_id] = descriptor
                        break

        for entity_id, descriptor in descriptors_to_create.items():
            if entity_id in created_entities:
                continue

            meta = DESCRIPTOR_MAP.get(descriptor)
            if meta is None:
                continue

            if meta.entity_type != "binary_sensor":
                created_entities.add(entity_id)
                continue

            vin = entity_id.split("|", 1)[0]

            _LOGGER.debug(
                "Creating binary_sensor for VIN=%s descriptor=%s",
                mask(vin),
                descriptor,
            )

            new_entities.append(
                BMWBinarySensor(coordinator, vin, descriptor, meta)
            )
            created_entities.add(entity_id)

        if new_entities:
            _LOGGER.info("✓ Adding %d binary sensors", len(new_entities))
            async_add_entities(new_entities)

    _add_new_entities()

    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_NEW_DESCRIPTORS,
            _add_new_entities,
        )
    )


class BMWBinarySensor(BinarySensorEntity, RestoreEntity):
    """BMW binary sensor with explicit type and state restoration."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: BMWCarDataCoordinator,
        vin: str,
        descriptor: str,
        meta: DescriptorMeta,
    ) -> None:
        """Initialize."""
        self.coordinator = coordinator
        self.vin = vin
        self.descriptor = descriptor
        self.meta = meta

        key = descriptor_to_key(descriptor)
        self._attr_unique_id = f"{vin}_{key}"
        self._attr_name = meta.name

        if meta.device_class:
            self._attr_device_class = meta.device_class
        if meta.icon:
            self._attr_icon = meta.icon

        self._attr_device_info = self._build_device_info()

    def _build_device_info(self) -> DeviceInfo:
        """Build device info."""
        return self.coordinator.device_info(self.vin)

    async def async_added_to_hass(self) -> None:
        """Subscribe to updates and restore last known state."""
        await super().async_added_to_hass()

        # Restore last known state
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state not in (None, "unknown", "unavailable"):
            _LOGGER.debug(
                "Restored state for %s: %s",
                self.descriptor,
                last_state.state,
            )
            # Convert HA state string back to the original value
            # For binary sensors, restore the raw value if we can
            restored_value: Any
            if last_state.state == "on":
                restored_value = self.meta.true_value if self.meta.true_value is not None else True
            elif last_state.state == "off":
                # Use a non-true placeholder so is_on returns False
                if self.meta.true_value is not None and isinstance(self.meta.true_value, str):
                    restored_value = "OFF_RESTORED"
                else:
                    restored_value = False
            else:
                restored_value = last_state.state

            self.coordinator.seed_value(
                self.vin,
                self.descriptor,
                restored_value,
            )

        @callback
        def _handle_signal(*args, **kwargs) -> None:
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_update_{self.vin}",
                _handle_signal,
            )
        )

    @property
    def is_on(self) -> bool | None:
        """Return if sensor is on."""
        value = self.coordinator.get_value(self.vin, self.descriptor)

        if value is None:
            return None

        # Specific true value defined
        if self.meta.true_value is not None:
            if value == self.meta.true_value:
                return True
            # BMW also sends text for booleans: "true" over REST, and codes
            # such as "ASN_isTrue" or "AC_LIMIT_ACTIVE" (see BMW's catalogue)
            if isinstance(value, str) and not isinstance(self.meta.true_value, str):
                text = value.strip().lower()
                if isinstance(self.meta.true_value, bool):
                    return text in _TRUE_TEXTS
                return text == str(self.meta.true_value).lower()
            return False

        # Boolean
        if isinstance(value, bool):
            return value

        # String: BMW's codes such as "wahr", "OPEN", "FLAP_LOCKED", "ASN_isFalse".
        # "INVALID", "UNKNOWN" and anything unrecognised count as unknown.
        if isinstance(value, str):
            return _text_state(value)

        # Numeric
        if isinstance(value, (int, float)):
            return bool(value)

        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes."""
        attrs: dict[str, Any] = {"descriptor": self.descriptor}

        timestamp = self.coordinator.get_timestamp(self.vin, self.descriptor)
        if timestamp:
            attrs["last_updated"] = timestamp

        return attrs

    # Note: We intentionally do NOT define `available` property.
    # This means the entity is ALWAYS available, and HA will keep the
    # last known is_on value when BMW doesn't send updates.
