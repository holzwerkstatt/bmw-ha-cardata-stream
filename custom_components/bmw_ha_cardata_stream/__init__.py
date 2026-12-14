"""The BMW CarData integration."""
from __future__ import annotations

from collections.abc import Callable
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .auth import BMWAuthError, BMWAuthTransientError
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
    except BMWAuthTransientError as err:
        # no internet / BMW down: retry later, do NOT ask for a new login
        await coordinator.async_shutdown()
        raise ConfigEntryNotReady(f"BMW not reachable: {err}") from err
    except BMWAuthError as err:
        _LOGGER.error("Authentication failed: %s", err)
        await coordinator.async_shutdown()
        raise ConfigEntryAuthFailed from err
    except Exception as err:
        _LOGGER.error("Setup failed: %s", err)
        await coordinator.async_shutdown()
        raise ConfigEntryNotReady from err

    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Home Assistant does not unload entries when it stops. Without this, paho's
    # thread keeps running and hands stream messages to an event loop that is
    # already closed (call_soon_threadsafe in the coordinator).
    # Once the listener has fired, its unsub must not be called again (Home
    # Assistant logs "Unable to remove unknown job listener"), so it is cleared.
    remove_stop_listener: Callable[[], None] | None = None

    async def _stop(_event: Event) -> None:
        nonlocal remove_stop_listener
        remove_stop_listener = None
        await coordinator.async_shutdown()

    @callback
    def _remove_stop_listener() -> None:
        if remove_stop_listener is not None:
            remove_stop_listener()

    remove_stop_listener = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _stop)
    entry.async_on_unload(_remove_stop_listener)

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        # Home Assistant does not unload a failed entry: stop the stream here,
        # or paho keeps running without an owner.
        hass.data[DOMAIN].pop(entry.entry_id, None)
        await coordinator.async_shutdown()
        raise

    # No update listener: the entry data changes with every token refresh,
    # and reloading on that would restart the integration every 50 minutes.
    # The reauth flow reloads the entry itself.

    # Register manual fetch service (uses API quota!)
    async def _handle_fetch_data(call: ServiceCall) -> None:
        """Manually fetch data via API. WARNING: uses API quota."""
        _LOGGER.warning(
            "Manual data fetch requested - uses BMW API quota (50/day limit)"
        )
        for coord in list(hass.data.get(DOMAIN, {}).values()):
            await coord._fetch_all_telematic_data()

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
