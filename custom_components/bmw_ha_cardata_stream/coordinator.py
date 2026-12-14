"""Coordinator for BMW CarData integration."""
from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BMWApi, BMWApiError, BMWRateLimitError
from .auth import BMWAuth, BMWAuthError, BMWAuthTransientError
from .const import (
    CONF_CLIENT_ID,
    CONF_CONTAINER_ID,
    CONF_CONTAINER_KEYS,
    CONF_EXTRA_DESCRIPTORS,
    CONTAINER_NAME,
    CONTAINER_PURPOSE,
    CONF_GCID,
    CONF_REFRESH_TOKEN,
    CONF_VEHICLE_INFO,
    CONF_VINS,
    DOMAIN,
    TOKEN_REFRESH_INTERVAL,
    WATCHDOG_INTERVAL_MINUTES,
)
from .descriptors import (
    CONTAINER_DESCRIPTORS,
    DESCRIPTOR_MAP,
    NO_ENTITY,
    descriptor_to_key,
    register_dynamic,
)
from .helpers import mask, mask_all
from .stream import BMWStream

_LOGGER = logging.getLogger(__name__)


def _model_of(info: dict[str, Any]) -> str | None:
    """Model name from BMW's basic data ("modelName"; "model" in old caches)."""
    for key in ("modelName", "model", "series"):
        value = info.get(key)
        if value and str(value) not in ("Unknown", "Unknown Model"):
            return str(value)
    return None


class BMWCarDataCoordinator(DataUpdateCoordinator):
    """Coordinator for BMW CarData."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        self.hass = hass
        self.entry = entry
        self.session = async_get_clientsession(hass)

        # Setup auth - load saved tokens
        # Pass our save callback so any token refresh persists immediately
        self.auth = BMWAuth(
            self.session,
            entry.data[CONF_CLIENT_ID],
            token_update_callback=self._persist_tokens,
        )
        self.auth.refresh_token = entry.data.get(CONF_REFRESH_TOKEN)
        self.auth.gcid = entry.data.get(CONF_GCID)

        # API client
        self.api = BMWApi(self.session, self.auth)

        # MQTT stream
        self.stream: BMWStream | None = None

        # Vehicle data: {vin: {descriptor: {value, timestamp, unit}}}
        self.vehicle_data: dict[str, dict[str, Any]] = {}

        # Vehicle metadata: {vin: {model, brand, year, ...}}
        self.vehicle_info: dict[str, dict[str, Any]] = {}

        # VINs we know about
        self.vins: list[str] = entry.data.get(CONF_VINS, [])

        # Descriptors BMW sent that are in no list: known again after a restart
        # (1.3.0 also stored NO_ENTITY descriptors here; they are dropped)
        self._extra_descriptors: dict[str, str] = {
            descriptor: entity_type
            for descriptor, entity_type in entry.data.get(
                CONF_EXTRA_DESCRIPTORS, {}
            ).items()
            if descriptor not in NO_ENTITY
        }
        for descriptor, entity_type in self._extra_descriptors.items():
            register_dynamic(descriptor, entity_type)

        # Token refresh task
        self._token_refresh_unsub: Any = None

        # Stream watchdog
        self._watchdog_unsub: Any = None
        self._stream_down_ticks = 0
        self._stream_lock = asyncio.Lock()
        self._shutting_down = False

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            # No polling: the entities listen to dispatcher signals, so the
            # coordinator would never run its update anyway. The stream is
            # supervised by _watchdog(), the REST API is only used on request.
            update_interval=None,
            always_update=False,
        )

    def _persist_tokens(self) -> None:
        """Save current tokens to config entry.

        Called automatically whenever tokens are refreshed.
        IMPORTANT: This ensures token rotation is persisted immediately.
        """
        if not self.auth.refresh_token:
            return

        try:
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={
                    **self.entry.data,
                    CONF_REFRESH_TOKEN: self.auth.refresh_token,
                    CONF_GCID: self.auth.gcid,
                },
            )

            # Hand the new id_token to the MQTT stream. The reconnect blocks
            # for seconds, so it must not run in the event loop.
            if self.stream and self.auth.id_token and not self._shutting_down:
                self.hass.async_create_task(
                    self._async_update_stream_token(self.auth.id_token)
                )

            _LOGGER.debug("Tokens persisted to config entry")
        except Exception as err:
            _LOGGER.error("Failed to persist tokens: %s", err)

    async def async_initial_setup(self) -> None:
        """Perform initial setup - rate-limit friendly.

        Strategy:
        1. Use cached VINs and vehicle_info from config entry if available
        2. Only call API if cache is missing
        3. Save successfully fetched data to config entry for next start
        4. NEVER fail integration setup due to API rate limits - MQTT can still work
        """
        # Make sure token is valid (this only refreshes, doesn't use API quota)
        try:
            await self.auth.ensure_token_valid()
        except Exception as err:
            _LOGGER.error("Token validation failed: %s", err)
            raise

        self._remove_no_entity_leftovers()

        # Load cached vehicle_info from config entry
        cached_info = self.entry.data.get(CONF_VEHICLE_INFO, {})
        if cached_info:
            self.vehicle_info = cached_info
            _LOGGER.info("Loaded cached vehicle info for %d vehicles", len(cached_info))

        # Get list of vehicles - try cache first
        if self.vins:
            _LOGGER.info(
                "Using cached VINs (%d): %s (skipping API call)",
                len(self.vins),
                mask_all(self.vins),
            )
        else:
            # No cached VINs - must call API
            try:
                _LOGGER.info("Fetching vehicle mappings from BMW API...")
                self.vins = await self.api.get_primary_vins()
                _LOGGER.info("Found %d vehicles: %s", len(self.vins), mask_all(self.vins))

                # Save to config entry so we don't need API next time
                if self.vins:
                    self.hass.config_entries.async_update_entry(
                        self.entry,
                        data={**self.entry.data, CONF_VINS: self.vins},
                    )
            except BMWApiError as err:
                _LOGGER.error("Failed to get vehicle mappings: %s", err)
                # Continue with empty list - MQTT may still deliver data

        # Get basic data ONLY for vehicles we don't have cached info for
        for vin in self.vins:
            if self.vehicle_info.get(vin, {}).get("brand") and _model_of(
                self.vehicle_info[vin]
            ):
                continue  # Skip - we have cached info

            try:
                _LOGGER.info("Fetching basic data for %s from BMW API...", mask(vin))
                basic_data = await self.api.get_basic_data(vin)
                self.vehicle_info[vin] = basic_data
                _LOGGER.info(
                    "Vehicle %s: %s %s",
                    mask(vin),
                    basic_data.get("brand", "Unknown"),
                    _model_of(basic_data) or "Unknown",
                )
            except BMWApiError as err:
                _LOGGER.warning("Failed to get basic data for %s: %s", mask(vin), err)
                # not cached: it is fetched again on the next start
                self.vehicle_info.setdefault(vin, {})

        # Save vehicle_info to config entry for future restarts
        known = {vin: info for vin, info in self.vehicle_info.items() if info}
        if known:
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={**self.entry.data, CONF_VEHICLE_INFO: known},
            )

        # Start MQTT stream (no API quota used)
        await self._start_stream()

        # Schedule periodic token refresh (no API quota used)
        self._schedule_token_refresh()

        # Supervise the stream (no API quota used)
        self._schedule_watchdog()

        # SKIP initial telematic fetch to save API quota
        # MQTT stream will provide data when BMW sends it
        # Or use the manual service call to fetch on demand
        _LOGGER.info(
            "Initial setup complete. Waiting for MQTT data "
            "(REST API only on request via the fetch_data service)."
        )

    def _remove_no_entity_leftovers(self) -> None:
        """Clean up what 1.3.0 created for NO_ENTITY descriptors.

        1.3.0 requested them over REST and turned them into text sensors
        ("Look Image" ...). They are removed from the stored list of extra
        descriptors and from the entity registry.
        """
        stored = self.entry.data.get(CONF_EXTRA_DESCRIPTORS, {})
        if any(descriptor in NO_ENTITY for descriptor in stored):
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={
                    **self.entry.data,
                    CONF_EXTRA_DESCRIPTORS: dict(self._extra_descriptors),
                },
            )

        registry = er.async_get(self.hass)
        for vin in self.vins:
            for descriptor in NO_ENTITY:
                unique_id = f"{vin}_{descriptor_to_key(descriptor)}"
                for platform in ("sensor", "binary_sensor"):
                    entity_id = registry.async_get_entity_id(
                        platform, DOMAIN, unique_id
                    )
                    if entity_id:
                        _LOGGER.info("Removing entity without content: %s", entity_id)
                        registry.async_remove(entity_id)

    async def _async_update_stream_token(self, id_token: str) -> None:
        """Reconnect the stream with a new token (in the executor)."""
        async with self._stream_lock:
            if self.stream is None or self._shutting_down:
                return
            await self.hass.async_add_executor_job(
                self.stream.update_token, id_token
            )

    def _schedule_watchdog(self) -> None:
        """Check the stream regularly and bring it back if it stays down."""
        from homeassistant.helpers.event import async_track_time_interval

        self._watchdog_unsub = async_track_time_interval(
            self.hass, self._watchdog, timedelta(minutes=WATCHDOG_INTERVAL_MINUTES)
        )

    async def _watchdog(self, _now: Any = None) -> None:
        """Restart the stream if it has been down for two checks in a row.

        paho reconnects on its own after short interruptions; this covers
        the cases where it has given up (disconnect storm) or never started.
        """
        if self._shutting_down:
            return
        if self.stream is not None and self.stream.is_connected:
            self._stream_down_ticks = 0
            return

        self._stream_down_ticks += 1
        if self._stream_down_ticks < 2:
            return

        try:
            await self.auth.ensure_token_valid()
        except BMWAuthError as err:
            _LOGGER.warning("Stream watchdog: no valid token (%s)", err)
            return

        async with self._stream_lock:
            if self._shutting_down:
                return
            if self.stream is None:
                await self._start_stream()
            elif not self.stream.is_connected and self.auth.id_token:
                _LOGGER.warning("BMW MQTT stream is down - reconnecting")
                self.stream.id_token = self.auth.id_token
                if await self.hass.async_add_executor_job(self.stream.reconnect):
                    _LOGGER.info("BMW MQTT stream reconnected")
        if self.stream is not None and self.stream.is_connected:
            self._stream_down_ticks = 0

    async def _start_stream(self) -> None:
        """Start the MQTT stream."""
        if not self.auth.gcid:
            _LOGGER.error("Cannot start stream - no GCID")
            return

        if not self.auth.id_token:
            _LOGGER.error("Cannot start stream - no ID token")
            return

        self.stream = BMWStream(
            gcid=self.auth.gcid,
            id_token=self.auth.id_token,  # ID token, not access token!
            on_message_callback=self._handle_stream_message,
            on_reconnect_needed=self._sync_token_refresh,
            vins=self.vins,  # Subscribe to specific gcid/vin topics
        )

        # Connect in executor (blocking)
        connected = await self.hass.async_add_executor_job(self.stream.connect)

        if connected:
            _LOGGER.info("BMW MQTT stream started successfully")
        else:
            _LOGGER.warning(
                "Failed to start BMW MQTT stream - the watchdog will retry"
            )

    def _sync_token_refresh(self) -> str | None:
        """Called from MQTT thread when reconnect is needed.

        Triggers an async token refresh and returns the new id_token.
        Returns None on failure.
        """
        if not self._loop_usable():
            return None
        try:
            # Schedule async refresh on main thread
            future = asyncio.run_coroutine_threadsafe(
                self.auth.refresh_access_token(),
                self.hass.loop,
            )
            # Wait up to 10 seconds
            future.result(timeout=10)
            return self.auth.id_token
        except Exception as err:
            _LOGGER.warning("Background token refresh failed: %s", err)
            return None

    def _handle_stream_message(self, vin: str, data: dict[str, Any]) -> None:
        """Handle incoming stream message (called from MQTT thread).

        Important: We DO NOT overwrite existing values with None/null.
        BMW sometimes sends null values, but we want to keep the last
        known value visible in HA.
        """
        # All changes to vehicle_data happen in the event loop, where the
        # entities read it.
        if not self._loop_usable():
            return
        try:
            self.hass.loop.call_soon_threadsafe(self._apply_stream_message, vin, data)
        except RuntimeError:
            # The loop closed between the check and the call (shutdown).
            pass

    def _loop_usable(self) -> bool:
        """False once shutdown began or the event loop is closed (MQTT thread)."""
        return not self._shutting_down and not self.hass.loop.is_closed()

    @callback
    def _apply_stream_message(self, vin: str, data: dict[str, Any]) -> None:
        """Store a stream message and notify the entities (event loop)."""
        if vin not in self.vehicle_data:
            self.vehicle_data[vin] = {}

        # Track if we have new descriptors
        had_new_descriptors = False
        extra_changed = False
        existing_descriptors = set(self.vehicle_data[vin].keys())

        # Update data
        for descriptor, value_obj in data.items():
            # Extract the actual value
            new_value = None
            if isinstance(value_obj, dict):
                new_value = value_obj.get("value")
            else:
                new_value = value_obj

            # Image, lists, files: no entity is meant to show them
            if descriptor in NO_ENTITY:
                continue

            # Skip null/None updates - keep last known value
            if new_value is None:
                _LOGGER.debug(
                    "Skipping None update for %s (keeping previous value)",
                    descriptor,
                )
                continue

            if descriptor not in existing_descriptors:
                had_new_descriptors = True
            self.vehicle_data[vin][descriptor] = value_obj

            # Not in any list (new at BMW): create a plain entity for it
            if descriptor not in DESCRIPTOR_MAP:
                entity_type = "binary_sensor" if isinstance(new_value, bool) else "sensor"
                register_dynamic(descriptor, entity_type)
                self._extra_descriptors[descriptor] = entity_type
                extra_changed = True
                had_new_descriptors = True
                _LOGGER.info("New BMW descriptor without definition: %s", descriptor)

        if extra_changed:
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={**self.entry.data, CONF_EXTRA_DESCRIPTORS: dict(self._extra_descriptors)},
            )

        self._dispatch_update(vin, had_new_descriptors)

    def _dispatch_update(self, vin: str, had_new_descriptors: bool = False) -> None:
        """Dispatch update signals (must be on main thread).

        Sends two signals:
        1. {DOMAIN}_update_{vin} - for existing entities to refresh
        2. {DOMAIN}_new_descriptors - to trigger discovery of new entities
        """
        # Always notify existing entities
        async_dispatcher_send(self.hass, f"{DOMAIN}_update_{vin}")

        # Trigger discovery if new descriptors arrived
        if had_new_descriptors:
            _LOGGER.debug(
                "New descriptors detected for %s, triggering discovery", mask(vin)
            )
            async_dispatcher_send(self.hass, f"{DOMAIN}_new_descriptors")

    async def _ensure_container(self, replace: str | None = None) -> str | None:
        """Return the id of the REST container, creating it if needed.

        Id and key list are stored in the config entry, so this normally costs
        no API call. A new container is created on first use, when an update
        changed the key list, or when BMW no longer accepts the stored one
        (`replace`). Containers this integration created earlier are deleted,
        because BMW allows only ten per account.
        """
        stored = self.entry.data.get(CONF_CONTAINER_ID)
        keys_hash = hashlib.sha256(
            "\n".join(CONTAINER_DESCRIPTORS).encode()
        ).hexdigest()[:16]
        if (
            stored
            and stored != replace
            and self.entry.data.get(CONF_CONTAINER_KEYS) == keys_hash
        ):
            return stored

        stale: list[str] = []
        if stored:
            stale.append(stored)
        else:
            # left over from an earlier installation of this integration
            for container in await self.api.list_containers():
                if (
                    isinstance(container, dict)
                    and container.get("name") == CONTAINER_NAME
                    and container.get("state", "ACTIVE") == "ACTIVE"
                    and container.get("containerId")
                ):
                    stale.append(container["containerId"])
        # The rejected container (`replace`) is deleted as well: a 403 may
        # also mean missing permissions, and the container would otherwise
        # stay on BMW's side and count towards the limit of ten.
        for container_id in stale:
            try:
                await self.api.delete_container(container_id)
            except BMWRateLimitError:
                raise
            except BMWApiError as err:
                _LOGGER.debug("Could not delete container %s: %s", container_id, err)

        created = await self.api.create_container(
            CONTAINER_NAME, CONTAINER_PURPOSE, CONTAINER_DESCRIPTORS
        )
        container_id = created.get("containerId")
        if not container_id:
            _LOGGER.error("BMW did not return a container id")
            return None
        _LOGGER.info("Created BMW CarData container %s", container_id)

        self.hass.config_entries.async_update_entry(
            self.entry,
            data={
                **self.entry.data,
                CONF_CONTAINER_ID: container_id,
                CONF_CONTAINER_KEYS: keys_hash,
            },
        )
        return container_id

    async def _fetch_all_telematic_data(self) -> None:
        """Fetch telematic data via REST API for all VINs (uses API quota)."""
        try:
            container_id = await self._ensure_container()
        except BMWRateLimitError:
            _LOGGER.warning("Rate limit hit, skipping fetch")
            return
        except BMWAuthError as err:
            _LOGGER.error("BMW refused the login, skipping fetch: %s", err)
            return
        except BMWApiError as err:
            _LOGGER.error("Could not prepare the BMW CarData container: %s", err)
            return
        if not container_id:
            return

        # A rejected container is replaced at most once per call. If BMW
        # also refuses the new one, the cause is not the container (e.g.
        # the API is not enabled in the portal) and a further container
        # would only use up quota and BMW's limit of ten containers.
        replaced = False
        for vin in self.vins:
            try:
                try:
                    data = await self.api.get_telematic_data(vin, container_id)
                except BMWRateLimitError:
                    raise
                except BMWApiError as err:
                    if err.status not in (400, 403) or replaced:
                        raise
                    # the stored container is gone or not ours any more
                    _LOGGER.warning(
                        "BMW rejected container %s (%s) - creating a new one",
                        container_id,
                        err,
                    )
                    replaced = True
                    container_id = await self._ensure_container(replace=container_id)
                    if not container_id:
                        return
                    data = await self.api.get_telematic_data(vin, container_id)

                if not data:
                    _LOGGER.warning("Empty telematic data response for %s", mask(vin))
                    continue

                parsed = self._parse_telematic_response(data)
                if parsed:
                    _LOGGER.info(
                        "Parsed %d descriptors from telematic API for %s",
                        len(parsed),
                        mask(vin),
                    )
                    # same path as the stream: keeps last values on null
                    self._apply_stream_message(vin, parsed)
                else:
                    _LOGGER.warning(
                        "No descriptors found in API response for %s (structure: %s)",
                        mask(vin),
                        self._describe_structure(data),
                    )

            except BMWRateLimitError:
                _LOGGER.warning("Rate limit hit, skipping fetch")
                break
            except BMWAuthError as err:
                # 401: the same token would fail for every other vehicle too
                _LOGGER.error("BMW refused the login, skipping fetch: %s", err)
                break
            except BMWApiError as err:
                _LOGGER.warning("Failed to fetch telematic data for %s: %s", mask(vin), err)

    def _parse_telematic_response(self, data: dict[str, Any]) -> dict[str, Any]:
        """Parse a telematic data response into {descriptor: {value, unit, timestamp}}.

        Format 2 is the one BMW documents; the others are kept as fallbacks.
        """
        parsed: dict[str, Any] = {}
        count = 0

        # Format 1: {"telematicData": [{"descriptor": ..., "value": ...}]}
        telematic = data.get("telematicData")
        if isinstance(telematic, list):
            for entry in telematic:
                if isinstance(entry, dict):
                    descriptor = entry.get("descriptor")
                    if descriptor:
                        parsed[descriptor] = {
                            "value": entry.get("value"),
                            "timestamp": entry.get("timestamp"),
                            "unit": entry.get("unit"),
                        }
                        count += 1
            if count > 0:
                return parsed

        # Format 2: {"telematicData": {descriptor: {value, ...}}}
        if isinstance(telematic, dict):
            for descriptor, value_obj in telematic.items():
                if isinstance(value_obj, dict):
                    parsed[descriptor] = value_obj
                else:
                    parsed[descriptor] = {"value": value_obj}
                count += 1
            if count > 0:
                return parsed

        # Format 3: {"data": [...]}
        data_list = data.get("data")
        if isinstance(data_list, list):
            for entry in data_list:
                if isinstance(entry, dict):
                    descriptor = entry.get("descriptor") or entry.get("name")
                    if descriptor:
                        parsed[descriptor] = {
                            "value": entry.get("value"),
                            "timestamp": entry.get("timestamp"),
                            "unit": entry.get("unit"),
                        }
                        count += 1
            if count > 0:
                return parsed

        # Format 4: top-level keys are descriptors
        for key, value in data.items():
            if key in ("vin", "timestamp", "telematicData", "data", "id"):
                continue
            if "." in key:
                if isinstance(value, dict):
                    parsed[key] = value
                else:
                    parsed[key] = {"value": value}
                count += 1

        return parsed

    def _describe_structure(self, payload: Any, max_depth: int = 2) -> str:
        """Describe payload structure for debugging."""
        if max_depth <= 0:
            return "..."
        if isinstance(payload, dict):
            items = list(payload.items())[:5]
            return "{" + ", ".join(
                f"{k}: {self._describe_structure(v, max_depth - 1)}"
                for k, v in items
            ) + ("...}" if len(payload) > 5 else "}")
        if isinstance(payload, list):
            if not payload:
                return "[]"
            return f"[{self._describe_structure(payload[0], max_depth - 1)}, ...({len(payload)} items)]"
        return type(payload).__name__

    async def _async_update_data(self) -> dict[str, Any]:
        """Not used for polling (update_interval is None); returns the cache."""
        return self.vehicle_data

    def _schedule_token_refresh(self) -> None:
        """Schedule periodic token refresh.

        Token persistence happens automatically via callback in BMWAuth.
        The MQTT stream auto-handles token-related disconnects.
        """
        from homeassistant.helpers.event import async_call_later

        async def _refresh(_now: Any) -> None:
            """Refresh token periodically."""
            try:
                await self.auth.refresh_access_token()
                _LOGGER.debug("Scheduled token refresh successful")
            except BMWAuthTransientError as err:
                _LOGGER.warning("Scheduled token refresh postponed: %s", err)
            except BMWAuthError as err:
                _LOGGER.error("Scheduled token refresh failed: %s", err)
                if "expired" in str(err).lower() or "invalid" in str(err).lower():
                    self.entry.async_start_reauth(self.hass)
            finally:
                if not self._shutting_down:
                    self._token_refresh_unsub = async_call_later(
                        self.hass, TOKEN_REFRESH_INTERVAL, _refresh
                    )

        self._token_refresh_unsub = async_call_later(
            self.hass, TOKEN_REFRESH_INTERVAL, _refresh
        )

    async def async_shutdown(self) -> None:
        """Shutdown coordinator."""
        self._shutting_down = True
        if self._token_refresh_unsub:
            self._token_refresh_unsub()
            self._token_refresh_unsub = None
        if self._watchdog_unsub:
            self._watchdog_unsub()
            self._watchdog_unsub = None

        async with self._stream_lock:
            if self.stream:
                await self.hass.async_add_executor_job(self.stream.disconnect)
                self.stream = None

    def device_info(self, vin: str) -> DeviceInfo:
        """Device description shared by all entities of a vehicle."""
        info = self.vehicle_info.get(vin) or {}
        brand = info.get("brand") or "BMW"
        model = _model_of(info) or "Unknown Model"
        return DeviceInfo(
            identifiers={(DOMAIN, vin)},
            name=f"{brand} {model}",
            manufacturer=brand,
            model=model,
            serial_number=vin,
        )

    def get_value(self, vin: str, descriptor: str) -> Any:
        """Get the latest value for a descriptor."""
        vehicle = self.vehicle_data.get(vin, {})
        entry = vehicle.get(descriptor)
        if isinstance(entry, dict):
            return entry.get("value")
        return entry

    def seed_value(self, vin: str, descriptor: str, value: Any) -> None:
        """Seed cached value from restored entity state.

        Called by entities on startup to populate the cache with their
        last known values, so they show data even before BMW sends a fresh
        update via MQTT.
        """
        if vin not in self.vehicle_data:
            self.vehicle_data[vin] = {}

        # Only seed if we don't already have fresher data from this session
        if descriptor in self.vehicle_data[vin]:
            return

        # Mark as seeded so we know the multiplier was already applied
        self.vehicle_data[vin][descriptor] = {
            "value": value,
            "_seeded": True,
        }

    def is_seeded(self, vin: str, descriptor: str) -> bool:
        """Check if the cached value was seeded (restored) vs fresh from BMW."""
        vehicle = self.vehicle_data.get(vin, {})
        entry = vehicle.get(descriptor)
        if isinstance(entry, dict):
            return entry.get("_seeded", False)
        return False

    def get_timestamp(self, vin: str, descriptor: str) -> Any:
        """Get the timestamp for a descriptor."""
        vehicle = self.vehicle_data.get(vin, {})
        entry = vehicle.get(descriptor)
        if isinstance(entry, dict):
            return entry.get("timestamp")
        return None

    def get_unit(self, vin: str, descriptor: str) -> Any:
        """Get the unit for a descriptor."""
        vehicle = self.vehicle_data.get(vin, {})
        entry = vehicle.get(descriptor)
        if isinstance(entry, dict):
            return entry.get("unit")
        return None
