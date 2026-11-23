"""Config flow for BMW CarData integration."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BMWApi
from .auth import BMWAuth, BMWAuthError, BMWAuthPending
from .const import (
    CONF_CLIENT_ID,
    CONF_GCID,
    CONF_REFRESH_TOKEN,
    CONF_VINS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class BMWCarDataConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle config flow for BMW CarData."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._client_id: str | None = None
        self._auth: BMWAuth | None = None
        self._auth_task: asyncio.Task | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle initial step - ask for client ID."""
        errors: dict[str, str] = {}

        if user_input is not None:
            client_id = user_input[CONF_CLIENT_ID].strip()

            # Basic UUID validation
            if len(client_id) != 36 or client_id.count("-") != 4:
                errors[CONF_CLIENT_ID] = "invalid_client_id"
            else:
                self._client_id = client_id
                session = async_get_clientsession(self.hass)
                self._auth = BMWAuth(session, self._client_id)

                try:
                    await self._auth.request_device_code()
                    # Move to authorization step
                    return await self.async_step_authorize()
                except BMWAuthError as err:
                    _LOGGER.error("Device code request failed: %s", err)
                    errors["base"] = "cannot_connect"
                except Exception:
                    _LOGGER.exception("Unexpected error")
                    errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_CLIENT_ID): str,
                }
            ),
            errors=errors,
            description_placeholders={
                "portal_url": "https://bmw-cardata.bmwgroup.com",
            },
        )

    async def async_step_authorize(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Display device code and wait for user authorization."""
        errors: dict[str, str] = {}

        if not self._auth:
            return self.async_abort(reason="no_auth")

        if user_input is not None:
            # User clicked "Submit" - actively poll for token
            try:
                # Try polling once
                await self._auth.poll_for_token()

                # Success! Try to discover vehicles
                api = BMWApi(self._auth.session, self._auth)

                vins = []
                try:
                    mappings = await api.get_vehicle_mappings()
                    vins = [m.get("vin") for m in mappings if m.get("vin")]
                    _LOGGER.info("Discovered %d vehicles", len(vins))
                except Exception as err:
                    _LOGGER.warning("Could not get vehicles yet: %s", err)

                # Check if this is a reauth flow
                if self.source == config_entries.SOURCE_REAUTH:
                    # Update existing entry with new tokens
                    existing_entry = self.hass.config_entries.async_get_entry(
                        self.context["entry_id"]
                    )
                    if existing_entry:
                        new_data = {
                            **existing_entry.data,
                            CONF_REFRESH_TOKEN: self._auth.refresh_token,
                            CONF_GCID: self._auth.gcid,
                        }
                        if vins:
                            new_data[CONF_VINS] = vins

                        self.hass.config_entries.async_update_entry(
                            existing_entry, data=new_data
                        )
                        await self.hass.config_entries.async_reload(
                            existing_entry.entry_id
                        )
                        return self.async_abort(reason="reauth_successful")

                # Normal new entry flow
                # Set unique ID based on GCID
                await self.async_set_unique_id(self._auth.gcid)
                self._abort_if_unique_id_configured()

                title = "BMW CarData"
                if vins:
                    title = f"BMW CarData ({len(vins)} vehicle{'s' if len(vins) > 1 else ''})"
                elif self._auth.gcid:
                    title = f"BMW CarData ({self._auth.gcid[:8]})"

                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_CLIENT_ID: self._client_id,
                        CONF_REFRESH_TOKEN: self._auth.refresh_token,
                        CONF_GCID: self._auth.gcid,
                        CONF_VINS: vins,
                    },
                )

            except BMWAuthPending:
                errors["base"] = "authorization_pending"
            except BMWAuthError as err:
                _LOGGER.error("Authorization error: %s", err)
                error_msg = str(err)
                if "expired" in error_msg.lower():
                    errors["base"] = "code_expired"
                else:
                    errors["base"] = "authorization_failed"
            except Exception:
                _LOGGER.exception("Unexpected error")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="authorize",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={
                "verification_url": self._auth.verification_url or "",
                "user_code": self._auth.user_code or "",
                "verification_url_complete": self._auth.verification_url_complete or "",
            },
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> FlowResult:
        """Handle reauth flow - existing client_id, just need new tokens."""
        self._client_id = entry_data.get(CONF_CLIENT_ID)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm reauth and start device flow."""
        if user_input is not None:
            # User confirmed, start the device flow
            session = async_get_clientsession(self.hass)
            self._auth = BMWAuth(session, self._client_id)

            try:
                await self._auth.request_device_code()
                return await self.async_step_authorize()
            except BMWAuthError as err:
                _LOGGER.error("Reauth device code request failed: %s", err)
                return self.async_show_form(
                    step_id="reauth_confirm",
                    errors={"base": "cannot_connect"},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({}),
        )
