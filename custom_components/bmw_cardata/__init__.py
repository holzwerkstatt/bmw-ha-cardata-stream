"""The BMW CarData integration."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .auth import BMWAuthError
from .const import DOMAIN
from .coordinator import BMWCarDataCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.DEVICE_TRACKER,
]

SERVICE_FETCH_DATA = "fetch_data"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up BMW CarData from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    coordinator = BMWCarDataCoordinator(hass, entry)

    try:
        # Initial setup: refresh token, fetch VINs (cached!), start MQTT
        await coordinator.auth.refresh_access_token()
        await coordinator.async_initial_setup()
    except BMWAuthError as err:
        _LOGGER.error("Authentication failed: %s", err)
        raise ConfigEntryAuthFailed from err
    except Exception as err:
        _LOGGER.error("Setup failed: %s", err)
        raise ConfigEntryNotReady from err

    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    # Register manual fetch service (uses API quota!)
    async def _handle_fetch_data(call: ServiceCall) -> None:
        """Manually fetch data via API. WARNING: uses API quota."""
        _LOGGER.warning(
            "Manual data fetch requested - uses BMW API quota (50/day limit)"
        )
        await coordinator._fetch_all_telematic_data()

    if not hass.services.has_service(DOMAIN, SERVICE_FETCH_DATA):
        hass.services.async_register(
            DOMAIN, SERVICE_FETCH_DATA, _handle_fetch_data
        )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        coordinator: BMWCarDataCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()

        # Remove service if no more entries
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_FETCH_DATA)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)
