"""BMW CarData REST API client."""
from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

import aiohttp

from .auth import BMWAuth, BMWAuthError
from .const import (
    BMW_BASIC_DATA_URL,
    BMW_TELEMATIC_URL,
    BMW_VEHICLE_MAPPINGS_URL,
)

_LOGGER = logging.getLogger(__name__)


class BMWApiError(Exception):
    """BMW API error."""


class BMWRateLimitError(BMWApiError):
    """Rate limit exceeded."""


class BMWApi:
    """BMW CarData REST API client."""

    def __init__(self, session: aiohttp.ClientSession, auth: BMWAuth) -> None:
        """Initialize."""
        self.session = session
        self.auth = auth

    async def _make_request(
        self,
        method: str,
        url: str,
        json_data: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Make an authenticated request to BMW API."""
        try:
            access_token = await self.auth.ensure_token_valid()
        except BMWAuthError as err:
            raise BMWApiError(f"Authentication error: {err}") from err

        headers = {
            "Authorization": f"Bearer {access_token}",
            "x-version": "v1",
            "x-correlation-id": str(uuid4()),
            "Accept": "application/json",
        }

        if json_data is not None:
            headers["Content-Type"] = "application/json"

        try:
            async with self.session.request(
                method,
                url,
                headers=headers,
                json=json_data,
            ) as resp:
                if resp.status == 429:
                    _LOGGER.warning("BMW API rate limit exceeded (429)")
                    raise BMWRateLimitError("Rate limit exceeded (50 calls/day)")

                if resp.status == 401:
                    _LOGGER.warning("BMW API returned 401 - token expired")
                    raise BMWAuthError("Unauthorized")

                if resp.status == 403:
                    text = await resp.text()
                    _LOGGER.error("BMW API 403 Forbidden: %s", text)
                    raise BMWApiError(f"Forbidden - check API permissions: {text[:200]}")

                if resp.status == 404:
                    _LOGGER.debug("BMW API 404 Not Found: %s", url)
                    return None

                if resp.status not in (200, 201, 204):
                    text = await resp.text()
                    _LOGGER.error(
                        "BMW API request failed: %s %s -> %d: %s",
                        method,
                        url,
                        resp.status,
                        text[:300],
                    )
                    raise BMWApiError(f"API request failed: HTTP {resp.status}")

                if resp.status == 204:
                    return None

                content_type = resp.headers.get("content-type", "")
                if "json" in content_type:
                    return await resp.json()

                return None

        except aiohttp.ClientError as err:
            _LOGGER.error("Network error: %s", err)
            raise BMWApiError(f"Network error: {err}") from err

    async def get_vehicle_mappings(self) -> list[dict[str, Any]]:
        """Get list of vehicle mappings (VINs)."""
        result = await self._make_request("GET", BMW_VEHICLE_MAPPINGS_URL)
        if not result:
            return []

        if isinstance(result, list):
            return result
        if isinstance(result, dict):
            return (
                result.get("mappings")
                or result.get("vehicles")
                or result.get("data")
                or []
            )
        return []

    async def get_basic_data(self, vin: str) -> dict[str, Any]:
        """Get basic vehicle data."""
        url = BMW_BASIC_DATA_URL.format(vin=vin)
        result = await self._make_request("GET", url)
        return result or {}

    async def get_telematic_data(self, vin: str) -> dict[str, Any]:
        """Get current telematic data."""
        url = BMW_TELEMATIC_URL.format(vin=vin)
        result = await self._make_request("GET", url)
        return result or {}
