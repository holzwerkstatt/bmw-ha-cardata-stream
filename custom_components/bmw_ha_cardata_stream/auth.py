"""BMW OAuth Device Code Flow with PKCE."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import secrets
import time
from typing import Any, Callable

import aiohttp

from .helpers import mask
from .const import (
    BMW_DEVICE_CODE_URL,
    BMW_OAUTH_SCOPES,
    BMW_TOKEN_URL,
)

_LOGGER = logging.getLogger(__name__)


class BMWAuthError(Exception):
    """BMW Authentication error."""


class BMWAuthTransientError(BMWAuthError):
    """Temporary failure (network, BMW server). The stored tokens may be fine."""


class BMWAuthPending(Exception):
    """User has not yet authorized."""


def _generate_pkce_pair() -> tuple[str, str]:
    """Generate a PKCE code_verifier and code_challenge pair.

    Returns:
        (code_verifier, code_challenge) tuple
    """
    # code_verifier: 43-128 character random string (base64url, no padding)
    code_verifier = (
        base64.urlsafe_b64encode(secrets.token_bytes(32))
        .decode("ascii")
        .rstrip("=")
    )

    # code_challenge: SHA256(code_verifier), base64url-encoded, no padding
    challenge_bytes = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = (
        base64.urlsafe_b64encode(challenge_bytes).decode("ascii").rstrip("=")
    )

    return code_verifier, code_challenge


class BMWAuth:
    """BMW OAuth Device Code Flow handler with PKCE."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        client_id: str,
        token_update_callback: Callable[[], Any] | None = None,
    ) -> None:
        """Initialize.

        Args:
            session: aiohttp session
            client_id: BMW Client ID
            token_update_callback: Optional callback called when tokens are updated.
                Use this to persist tokens to storage.
        """
        self.session = session
        self.client_id = client_id
        self._token_update_callback = token_update_callback

        # Token data
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.id_token: str | None = None
        self.gcid: str | None = None
        self.expires_at: float = 0
        self.id_token_expires_at: float = 0

        # Device flow data
        self.device_code: str | None = None
        self.user_code: str | None = None
        self.verification_url: str | None = None
        self.verification_url_complete: str | None = None
        self.interval: int = 5
        self.expires_in: int = 600

        # PKCE
        self.code_verifier: str | None = None
        self.code_challenge: str | None = None

        # One refresh at a time: BMW rotates the refresh token, so a second
        # request with the same (now used) token fails with invalid_grant.
        self._refresh_lock = asyncio.Lock()
        self._refresh_count = 0

    def set_token_update_callback(
        self, callback: Callable[[], Any] | None
    ) -> None:
        """Set callback to be called when tokens are updated."""
        self._token_update_callback = callback

    async def request_device_code(self) -> dict[str, Any]:
        """Request a device code for OAuth flow with PKCE."""
        # Generate PKCE pair (REQUIRED by BMW)
        self.code_verifier, self.code_challenge = _generate_pkce_pair()

        data = {
            "client_id": self.client_id,
            "response_type": "device_code",
            "scope": BMW_OAUTH_SCOPES,
            "code_challenge": self.code_challenge,
            "code_challenge_method": "S256",
        }

        _LOGGER.debug("Requesting device code from %s", BMW_DEVICE_CODE_URL)

        try:
            async with self.session.post(
                BMW_DEVICE_CODE_URL,
                data=data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
            ) as resp:
                response_text = await resp.text()

                if resp.status != 200:
                    _LOGGER.error(
                        "Device code request failed: %d - %s",
                        resp.status,
                        response_text,
                    )
                    raise BMWAuthError(
                        f"Device code request failed: HTTP {resp.status} - {response_text[:200]}"
                    )

                try:
                    result = await resp.json()
                except Exception as err:
                    _LOGGER.error("Failed to parse device code response: %s", response_text)
                    raise BMWAuthError(f"Invalid response: {response_text[:200]}") from err

                self.device_code = result.get("device_code")
                self.user_code = result.get("user_code")
                self.verification_url = result.get("verification_uri")
                self.verification_url_complete = result.get("verification_uri_complete")
                self.interval = result.get("interval", 5)
                self.expires_in = result.get("expires_in", 600)

                if not self.device_code or not self.user_code:
                    raise BMWAuthError(f"Incomplete device code response: {result}")

                _LOGGER.info(
                    "Device code received. Visit: %s and enter: %s",
                    self.verification_url,
                    self.user_code,
                )

                return result

        except aiohttp.ClientError as err:
            _LOGGER.error("Network error requesting device code: %s", err)
            raise BMWAuthError(f"Network error: {err}") from err

    async def poll_for_token(self) -> bool:
        """Poll the token endpoint to check if user has authorized.

        Returns True if authorization is complete.
        Raises BMWAuthPending if user has not yet authorized.
        Raises BMWAuthError on permanent failures.
        """
        if not self.device_code:
            raise BMWAuthError("No device code - call request_device_code first")

        if not self.code_verifier:
            raise BMWAuthError("No code verifier - PKCE flow broken")

        # IMPORTANT: code_verifier is required for PKCE!
        data = {
            "client_id": self.client_id,
            "device_code": self.device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "code_verifier": self.code_verifier,
        }

        _LOGGER.debug("Polling token endpoint")

        try:
            async with self.session.post(
                BMW_TOKEN_URL,
                data=data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
            ) as resp:
                response_text = await resp.text()

                try:
                    result = await resp.json() if response_text else {}
                except Exception:
                    result = {}

                if resp.status == 200:
                    # Success! Store tokens
                    self._store_tokens(result)
                    _LOGGER.info("Successfully authenticated with BMW (gcid=%s)", mask(self.gcid))
                    return True

                # Error responses
                error = result.get("error", "")
                error_description = result.get("error_description", "")

                _LOGGER.debug(
                    "Token poll status=%d error=%s description=%s",
                    resp.status,
                    error,
                    error_description,
                )

                if error == "authorization_pending":
                    raise BMWAuthPending()

                if error == "slow_down":
                    self.interval += 5
                    raise BMWAuthPending()

                if error == "expired_token":
                    raise BMWAuthError("Device code expired - please restart authentication")

                if error == "access_denied":
                    raise BMWAuthError("Access was denied by user")

                # Other error
                raise BMWAuthError(
                    f"Token request failed: {error} - {error_description or response_text[:200]}"
                )

        except aiohttp.ClientError as err:
            _LOGGER.error("Network error during token poll: %s", err)
            raise BMWAuthError(f"Network error: {err}") from err

    async def refresh_access_token(self, refresh_token: str | None = None) -> bool:
        """Refresh the access token using a refresh token.

        Callers that arrive while another refresh is running wait for it and
        use its result instead of sending the old refresh token again.
        """
        count_at_call = self._refresh_count
        async with self._refresh_lock:
            if refresh_token is None and self._refresh_count != count_at_call:
                return True   # refreshed while we were waiting
            await self._request_new_tokens(refresh_token)
            self._refresh_count += 1
            return True

    async def _request_new_tokens(self, refresh_token: str | None = None) -> None:
        """Exchange the refresh token for new tokens (one HTTP request)."""
        token_to_use = refresh_token or self.refresh_token

        if not token_to_use:
            raise BMWAuthError("No refresh token available")

        # NOTE: Per BMW CarData docs, refresh_token request does NOT include 'scope'
        # The original scopes are kept implicitly. Including 'scope' causes HTTP 400.
        data = {
            "client_id": self.client_id,
            "refresh_token": token_to_use,
            "grant_type": "refresh_token",
        }

        try:
            async with self.session.post(
                BMW_TOKEN_URL,
                data=data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
            ) as resp:
                response_text = await resp.text()

                if resp.status >= 500 or resp.status == 429:
                    _LOGGER.warning(
                        "Token refresh temporarily failed: HTTP %d - %s",
                        resp.status,
                        response_text[:200],
                    )
                    raise BMWAuthTransientError(
                        f"Token refresh temporarily failed: HTTP {resp.status}"
                    )

                if resp.status != 200:
                    # Try to parse error details
                    try:
                        import json as _json
                        error_data = _json.loads(response_text) if response_text else {}
                        error = error_data.get("error", "")
                        error_desc = error_data.get("error_description", "")

                        _LOGGER.error(
                            "Token refresh failed: HTTP %d - error=%s description=%s body=%s",
                            resp.status,
                            error,
                            error_desc,
                            response_text[:300],
                        )

                        # Check for specific errors
                        if error == "invalid_grant" or "expired" in error_desc.lower():
                            raise BMWAuthError(
                                "Refresh token expired or invalid. "
                                "Please re-authenticate via Settings → Devices → BMW CarData Stream → Reconfigure"
                            )

                        raise BMWAuthError(
                            f"Token refresh failed: HTTP {resp.status} - {error}: {error_desc or response_text[:200]}"
                        )
                    except BMWAuthError:
                        raise
                    except Exception:
                        _LOGGER.error(
                            "Token refresh failed: HTTP %d - %s",
                            resp.status,
                            response_text[:300],
                        )
                        raise BMWAuthError(
                            f"Token refresh failed: HTTP {resp.status} - {response_text[:200]}"
                        )

                try:
                    result = await resp.json() if response_text else {}
                except Exception as err:
                    raise BMWAuthError(f"Invalid token response: {err}") from err

                self._store_tokens(result)
                _LOGGER.debug("Successfully refreshed access token")

        except aiohttp.ClientError as err:
            _LOGGER.warning("Network error during token refresh: %s", err)
            raise BMWAuthTransientError(f"Network error: {err}") from err
        except TimeoutError as err:
            _LOGGER.warning("Timeout during token refresh")
            raise BMWAuthTransientError("Timeout during token refresh") from err

    def _store_tokens(self, token_response: dict[str, Any]) -> None:
        """Store tokens from response and notify callback."""
        self.access_token = token_response.get("access_token")
        self.id_token = token_response.get("id_token")
        self.refresh_token = token_response.get("refresh_token", self.refresh_token)
        self.gcid = token_response.get("gcid", self.gcid)

        expires_in = token_response.get("expires_in", 3600)
        self.expires_at = time.time() + expires_in - 120  # Refresh 2 minutes early
        self.id_token_expires_at = self.expires_at

        # Notify callback so tokens can be persisted
        if self._token_update_callback:
            try:
                self._token_update_callback()
            except Exception as err:
                _LOGGER.error("Token update callback failed: %s", err)

    @property
    def is_token_valid(self) -> bool:
        """Check if access token is still valid."""
        return self.access_token is not None and time.time() < self.expires_at

    async def ensure_token_valid(self) -> str:
        """Ensure the access token is valid, refresh if needed."""
        if not self.is_token_valid:
            if not self.refresh_token:
                raise BMWAuthError("No valid token and no refresh token")
            await self.refresh_access_token()

        if not self.access_token:
            raise BMWAuthError("Could not obtain valid access token")

        return self.access_token
