"""Coordinator for BMW CarData integration."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BMWApi, BMWApiError, BMWRateLimitError
from .auth import BMWAuth, BMWAuthError
from .const import (
    CONF_CLIENT_ID,
    CONF_GCID,
    CONF_REFRESH_TOKEN,
    CONF_VEHICLE_INFO,
    CONF_VINS,
    DOMAIN,
    SCAN_INTERVAL_MINUTES,
    TOKEN_REFRESH_INTERVAL,
)
from .stream import BMWStream

_LOGGER = logging.getLogger(__name__)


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

        # Token refresh task
        self._token_refresh_unsub: Any = None

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=SCAN_INTERVAL_MINUTES),
            # Don't trigger update if data hasn't changed
            # This also prevents entities from going "unavailable" on no-data updates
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

            # Also update MQTT stream with new id_token if connected
            if self.stream and self.auth.id_token:
                self.stream.update_token(self.auth.id_token)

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
                self.vins,
            )
        else:
            # No cached VINs - must call API
            try:
                _LOGGER.info("Fetching vehicle mappings from BMW API...")
                mappings = await self.api.get_vehicle_mappings()
                self.vins = [m.get("vin") for m in mappings if m.get("vin")]
                _LOGGER.info("Found %d vehicles: %s", len(self.vins), self.vins)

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
            if vin in self.vehicle_info:
                continue  # Skip - we have cached info

            try:
                _LOGGER.info("Fetching basic data for %s from BMW API...", vin)
                basic_data = await self.api.get_basic_data(vin)
                self.vehicle_info[vin] = basic_data
                _LOGGER.info(
                    "Vehicle %s: %s %s",
                    vin,
                    basic_data.get("brand", "Unknown"),
                    basic_data.get("model", "Unknown"),
                )
            except BMWApiError as err:
                _LOGGER.warning("Failed to get basic data for %s: %s", vin, err)
                self.vehicle_info[vin] = {"model": "Unknown", "brand": "BMW"}

        # Save vehicle_info to config entry for future restarts
        if self.vehicle_info:
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={**self.entry.data, CONF_VEHICLE_INFO: self.vehicle_info},
            )

        # Start MQTT stream (no API quota used)
        await self._start_stream()

        # Schedule periodic token refresh (no API quota used)
        self._schedule_token_refresh()

        # SKIP initial telematic fetch to save API quota
        # MQTT stream will provide data when BMW sends it
        # Or use the manual service call to fetch on demand
        _LOGGER.info(
            "Initial setup complete. Waiting for MQTT data. "
            "API polling fallback every %d minutes.",
            SCAN_INTERVAL_MINUTES,
        )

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
                "Failed to start BMW MQTT stream - falling back to API polling"
            )

    def _sync_token_refresh(self) -> str | None:
        """Called from MQTT thread when reconnect is needed.

        Triggers an async token refresh and returns the new id_token.
        Returns None on failure.
        """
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
        if vin not in self.vehicle_data:
            self.vehicle_data[vin] = {}

        # Track if we have new descriptors
        had_new_descriptors = False
        existing_descriptors = set(self.vehicle_data[vin].keys())

        # Update data
        for descriptor, value_obj in data.items():
            # Extract the actual value
            new_value = None
            if isinstance(value_obj, dict):
                new_value = value_obj.get("value")
            else:
                new_value = value_obj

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

        # Notify entities (must be threadsafe)
        self.hass.loop.call_soon_threadsafe(
            self._dispatch_update, vin, had_new_descriptors
        )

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
            _LOGGER.debug("New descriptors detected for %s, triggering discovery", vin)
            async_dispatcher_send(self.hass, f"{DOMAIN}_new_descriptors")

    async def _fetch_all_telematic_data(self) -> None:
        """Fetch telematic data via REST API for all VINs."""
        for vin in self.vins:
            try:
                data = await self.api.get_telematic_data(vin)

                if not data:
                    _LOGGER.warning("Empty telematic data response for %s", vin)
                    continue

                if vin not in self.vehicle_data:
                    self.vehicle_data[vin] = {}

                _LOGGER.info(
                    "Telematic API response for %s structure: %s",
                    vin,
                    self._describe_structure(data),
                )

                # Try multiple response formats
                count = self._parse_telematic_response(vin, data)

                if count > 0:
                    _LOGGER.info(
                        "✓ Parsed %d descriptors from telematic API for %s",
                        count,
                        vin,
                    )
                    # Dispatch with discovery flag
                    self._dispatch_update(vin, had_new_descriptors=True)
                else:
                    _LOGGER.warning(
                        "No descriptors found in API response for %s. Full response: %s",
                        vin,
                        str(data)[:500],
                    )

            except BMWRateLimitError:
                _LOGGER.warning("Rate limit hit, skipping fetch")
                break
            except BMWApiError as err:
                _LOGGER.warning("Failed to fetch telematic data for %s: %s", vin, err)

    def _parse_telematic_response(self, vin: str, data: dict[str, Any]) -> int:
        """Parse telematic data response - supports multiple formats."""
        count = 0

        # Format 1: {"telematicData": [{"descriptor": ..., "value": ...}]}
        telematic = data.get("telematicData")
        if isinstance(telematic, list):
            for entry in telematic:
                if isinstance(entry, dict):
                    descriptor = entry.get("descriptor")
                    if descriptor:
                        self.vehicle_data[vin][descriptor] = {
                            "value": entry.get("value"),
                            "timestamp": entry.get("timestamp"),
                            "unit": entry.get("unit"),
                        }
                        count += 1
            if count > 0:
                return count

        # Format 2: {"telematicData": {descriptor: {value, ...}}}
        if isinstance(telematic, dict):
            for descriptor, value_obj in telematic.items():
                if isinstance(value_obj, dict):
                    self.vehicle_data[vin][descriptor] = value_obj
                else:
                    self.vehicle_data[vin][descriptor] = {"value": value_obj}
                count += 1
            if count > 0:
                return count

        # Format 3: {"data": [...]}
        data_list = data.get("data")
        if isinstance(data_list, list):
            for entry in data_list:
                if isinstance(entry, dict):
                    descriptor = entry.get("descriptor") or entry.get("name")
                    if descriptor:
                        self.vehicle_data[vin][descriptor] = {
                            "value": entry.get("value"),
                            "timestamp": entry.get("timestamp"),
                            "unit": entry.get("unit"),
                        }
                        count += 1
            if count > 0:
                return count

        # Format 4: top-level keys are descriptors
        for key, value in data.items():
            if key in ("vin", "timestamp", "telematicData", "data", "id"):
                continue
            if "." in key:
                if isinstance(value, dict):
                    self.vehicle_data[vin][key] = value
                else:
                    self.vehicle_data[vin][key] = {"value": value}
                count += 1

        return count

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
        """Periodic update - very conservative to save API quota.

        Only fetches via API if:
        - MQTT is not connected AND
        - We have no data yet for any vehicle
        """
        try:
            # If MQTT is connected and we have data, don't waste API calls
            if self.stream and self.stream.is_connected:
                if self.vehicle_data and any(self.vehicle_data.values()):
                    _LOGGER.debug("MQTT connected and data present - skipping API poll")
                    return self.vehicle_data

            # MQTT not connected - try to reconnect first
            if self.stream and not self.stream.is_connected:
                _LOGGER.warning("MQTT not connected - attempting reconnect")
                reconnected = await self.hass.async_add_executor_job(
                    self.stream.reconnect
                )
                if reconnected:
                    _LOGGER.info("MQTT reconnected successfully")
                    return self.vehicle_data

            # Only as last resort: API fallback
            # Check if we even need it (do we have ANY data?)
            has_any_data = any(
                len(d) > 0 for d in self.vehicle_data.values()
            )

            if not has_any_data:
                _LOGGER.warning(
                    "No data from MQTT, attempting API fallback (uses API quota!)"
                )
                await self._fetch_all_telematic_data()
            else:
                _LOGGER.debug(
                    "Have existing data, skipping API fallback to save quota"
                )

            return self.vehicle_data

        except Exception as err:
            # Don't fail the integration - just log
            _LOGGER.error("Update error (will retry next cycle): %s", err)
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
            except BMWAuthError as err:
                _LOGGER.error("Scheduled token refresh failed: %s", err)
                if "expired" in str(err).lower() or "invalid" in str(err).lower():
                    self.entry.async_start_reauth(self.hass)
            finally:
                self._token_refresh_unsub = async_call_later(
                    self.hass, TOKEN_REFRESH_INTERVAL, _refresh
                )

        self._token_refresh_unsub = async_call_later(
            self.hass, TOKEN_REFRESH_INTERVAL, _refresh
        )

    async def async_shutdown(self) -> None:
        """Shutdown coordinator."""
        if self._token_refresh_unsub:
            self._token_refresh_unsub()

        if self.stream:
            await self.hass.async_add_executor_job(self.stream.disconnect)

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
