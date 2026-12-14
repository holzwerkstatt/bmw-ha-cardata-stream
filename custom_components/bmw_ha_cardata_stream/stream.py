"""BMW CarData MQTT Stream client.

Key points:
- MQTT v5.0 with clean session
- BMW delivers with QoS 0, whatever is requested
- Username = GCID, Password = id_token
- Topic format: <GCID>/<VIN> (specific, not wildcard with #)
- Reconnect every ~45 min when token expires
"""
from __future__ import annotations

import json
import logging
import ssl
import threading
import time
from typing import Any, Callable

import paho.mqtt.client as mqtt
from paho.mqtt.properties import Properties
from paho.mqtt.packettypes import PacketTypes

from .const import BMW_MQTT_HOST, BMW_MQTT_KEEPALIVE, BMW_MQTT_PORT
from .helpers import is_location, mask, redact

_LOGGER = logging.getLogger(__name__)

# CONNACK/DISCONNECT properties worth logging. ReasonString and ServerReference are
# free text from the server and go through redact() like every other value.
_LOGGED_PROPERTIES = (
    "ServerKeepAlive",
    "SessionExpiryInterval",
    "ReceiveMaximum",
    "MaximumQoS",
    "MaximumPacketSize",
    "TopicAliasMaximum",
    "ReasonString",
    "ServerReference",
)


def describe_properties(properties: Any, *identifiers: Any) -> str:
    """Return the logged MQTT v5 properties as 'Name=value, ...' ('-' if none).

    The identifiers (GCID) and anything shaped like a VIN are masked.
    """
    if properties is None:
        return "-"
    parts = [
        f"{name}={redact(getattr(properties, name), *identifiers)}"
        for name in _LOGGED_PROPERTIES
        if hasattr(properties, name)
    ]
    return ", ".join(parts) or "-"


class BMWStream:
    """BMW CarData MQTT v5 Stream client."""

    def __init__(
        self,
        gcid: str,
        id_token: str,
        on_message_callback: Callable[[str, dict[str, Any]], None],
        on_reconnect_needed: Callable[[], str | None] | None = None,
        vins: list[str] | None = None,
    ) -> None:
        """Initialize the stream client."""
        self.gcid = gcid
        self.id_token = id_token
        self.vins = vins or []
        self._on_message_callback = on_message_callback
        self._on_reconnect_needed = on_reconnect_needed

        self._client: mqtt.Client | None = None
        self._connected = False
        self._lock = threading.Lock()
        self._message_count = 0
        self._intentional_disconnect = False
        self._disconnect_count = 0
        self._last_disconnect_time = 0.0
        self._connected_at = 0.0

    def update_token(self, id_token: str) -> None:
        """Update the ID token and force full reconnect.

        BMW invalidates the MQTT connection when the underlying token expires.
        We must do a FULL reconnect (not just disconnect) because paho-mqtt
        does not auto-reconnect after an intentional disconnect.
        """
        with self._lock:
            old_token = self.id_token
            self.id_token = id_token

            if not self._client:
                _LOGGER.warning("update_token called but no client exists")
                return

            if old_token == id_token:
                _LOGGER.debug("Token unchanged, skipping reconnect")
                return

            _LOGGER.info("Token updated - performing full MQTT reconnect")

        # Full reconnect outside lock to avoid deadlock
        try:
            # Step 1: Stop current connection cleanly
            self._intentional_disconnect = True
            try:
                self._client.loop_stop()
            except Exception as err:
                _LOGGER.debug("loop_stop error (expected): %s", err)
            try:
                self._client.disconnect()
            except Exception as err:
                _LOGGER.debug("disconnect error (expected): %s", err)

            # Step 2: Update credentials
            self._client.username_pw_set(self.gcid, id_token)
            self._connected = False

            # Step 3: Wait briefly for clean shutdown
            time.sleep(1)

            # Step 4: Reconnect with new token
            self._intentional_disconnect = False

            try:
                # Use reconnect() which uses existing connection params
                self._client.reconnect()
                self._client.loop_start()

                # Wait up to 15s for connection
                start = time.time()
                while not self._connected and (time.time() - start) < 15:
                    time.sleep(0.1)

                if self._connected:
                    _LOGGER.info("✓ MQTT reconnected with new token")
                else:
                    _LOGGER.warning("MQTT reconnect timed out - will retry")
            except Exception as err:
                _LOGGER.error("MQTT reconnect failed: %s - will rebuild client", err)
                # Last resort: full client rebuild
                self._rebuild_client()
        except Exception as err:
            _LOGGER.exception("Critical error during token update: %s", err)

    def _rebuild_client(self) -> None:
        """Rebuild MQTT client from scratch (fallback if reconnect fails)."""
        _LOGGER.info("Rebuilding MQTT client from scratch")
        try:
            if self._client:
                try:
                    self._client.loop_stop()
                except Exception:
                    pass
        finally:
            self._client = None
            self._connected = False
            self._intentional_disconnect = False

        # Recreate client by calling connect()
        self.connect()

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        """Handle MQTT v5 connection."""
        rc_int = self._reason_code_to_int(reason_code)

        if rc_int == 0:
            self._connected = True
            self._disconnect_count = 0
            self._connected_at = time.monotonic()
            _LOGGER.info(
                "✓ Connected to BMW MQTT (gcid=%s, keepalive=%ss, server: %s)",
                mask(self.gcid),
                BMW_MQTT_KEEPALIVE,
                describe_properties(properties, self.gcid),
            )

            # Subscribe per vehicle (BMW delivers with QoS 0 in any case)
            # Format: <GCID>/<VIN> - one subscription per vehicle
            if self.vins:
                for vin in self.vins:
                    topic = f"{self.gcid}/{vin}"
                    result, _mid = client.subscribe(topic, qos=1)
                    if result == mqtt.MQTT_ERR_SUCCESS:
                        _LOGGER.info("✓ Subscribed to vehicle %s (QoS 1)", mask(vin))
                    else:
                        _LOGGER.error(
                            "✗ Failed to subscribe to vehicle %s: %s", mask(vin), result
                        )
            else:
                # Fallback: subscribe to wildcard if no VINs known yet
                topic = f"{self.gcid}/+"
                result, _mid = client.subscribe(topic, qos=1)
                _LOGGER.warning(
                    "No VINs known, subscribing to wildcard %s/+ (rc=%s)",
                    mask(self.gcid),
                    result,
                )
        else:
            error_msg = {
                1: "incorrect protocol version",
                2: "invalid client ID",
                3: "server unavailable",
                4: "bad credentials",
                5: "not authorised",
                128: "unspecified error",
                131: "implementation specific error",
                133: "client identifier not valid",
                134: "bad username or password",
                135: "not authorized",
                136: "server unavailable",
                144: "topic name invalid",
            }.get(rc_int, "unknown error")
            _LOGGER.error(
                "✗ Connect failed: %s (rc=%s)", error_msg, reason_code
            )

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        """Handle MQTT v5 disconnection."""
        self._connected = False
        rc_int = self._reason_code_to_int(reason_code)
        # How long this connection held; None if it never got a CONNACK.
        held = time.monotonic() - self._connected_at if self._connected_at else None
        self._connected_at = 0.0

        if self._intentional_disconnect:
            _LOGGER.debug("MQTT disconnected (intentional)")
            return

        # Track disconnect storm
        now = time.time()
        if now - self._last_disconnect_time < 300:
            self._disconnect_count += 1
        else:
            self._disconnect_count = 1
        self._last_disconnect_time = now

        if self._disconnect_count >= 5:
            _LOGGER.error(
                "Disconnect storm (%d in 5min). Stopping reconnects. "
                "Check: 1) Stream subscription in BMW portal, "
                "2) VINs are correct, 3) Token is valid",
                self._disconnect_count,
            )
            try:
                self._intentional_disconnect = True
                client.loop_stop()
            except Exception:
                pass
            return

        from_server = getattr(disconnect_flags, "is_disconnect_packet_from_server", None)
        _LOGGER.warning(
            "MQTT disconnected (rc=%s, count=%d, from_server=%s, after=%s, server: %s)"
            " - paho will auto-reconnect",
            reason_code,
            self._disconnect_count,
            from_server,
            f"{held:.1f}s" if held is not None else "?",
            describe_properties(properties, self.gcid),
        )

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        """Handle incoming MQTT message."""
        try:
            self._message_count += 1
            payload_str = msg.payload.decode("utf-8")

            _LOGGER.debug(
                "📨 MQTT msg #%d on '%s' (%d bytes)",
                self._message_count,
                redact(msg.topic, self.gcid),
                len(msg.payload),
            )

            try:
                payload = json.loads(payload_str)
            except json.JSONDecodeError as err:
                _LOGGER.error(
                    "JSON parse error: %s. Payload: %s",
                    err,
                    redact(payload_str[:200], self.gcid),
                )
                return

            # VIN extraction - BMW sends VIN at top-level
            vin = self._extract_vin(payload, msg.topic)
            if not vin:
                _LOGGER.warning("No VIN in message")
                return

            # Data extraction - BMW format: {"vin": ..., "data": {descriptor: {value, timestamp}}}
            descriptors = self._extract_descriptors(payload)

            if descriptors:
                _LOGGER.debug(
                    "✓ Got %d descriptors for %s", len(descriptors), mask(vin)
                )
                # Position and destination stay out of the log, even at debug
                for desc, val in descriptors.items():
                    if is_location(desc):
                        val_str = "(hidden)"
                    elif val:
                        val_str = redact(str(val)[:100], self.gcid)
                    else:
                        val_str = "(empty)"
                    _LOGGER.debug("  📍 %s = %s", desc, val_str)
                self._on_message_callback(vin, descriptors)
            else:
                _LOGGER.warning(
                    "No data in message. Structure: %s",
                    self._describe(payload),
                )

        except Exception as err:
            _LOGGER.exception("Message processing error: %s", err)

    def _extract_vin(self, payload: Any, topic: str) -> str | None:
        """Extract VIN."""
        if isinstance(payload, dict):
            vin = payload.get("vin")
            if vin:
                return vin

        # Topic: <gcid>/<vin>
        if topic and "/" in topic:
            parts = topic.split("/")
            if len(parts) >= 2:
                last = parts[-1]
                if len(last) == 17 and last.isalnum():
                    return last

        return None

    def _extract_descriptors(self, payload: Any) -> dict[str, Any]:
        """Extract descriptor data from BMW format."""
        if not isinstance(payload, dict):
            return {}

        result: dict[str, Any] = {}

        # BMW format: {"vin": ..., "data": {descriptor: {value, timestamp}}}
        data = payload.get("data")
        if isinstance(data, dict):
            for desc, val in data.items():
                if isinstance(val, dict):
                    result[desc] = val
                else:
                    result[desc] = {"value": val}
            return result

        # Fallback formats
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict):
                    desc = (
                        entry.get("descriptor")
                        or entry.get("name")
                        or entry.get("id")
                    )
                    if desc:
                        result[desc] = {
                            "value": entry.get("value"),
                            "timestamp": entry.get("timestamp"),
                            "unit": entry.get("unit"),
                        }
            return result

        # Top-level descriptor keys
        for key, value in payload.items():
            if key in ("vin", "timestamp", "id", "type", "version"):
                continue
            if "." in key:
                if isinstance(value, dict):
                    result[key] = value
                else:
                    result[key] = {"value": value}

        return result

    def _describe(self, obj: Any, depth: int = 2) -> str:
        """Describe object structure."""
        if depth <= 0:
            return "..."
        if isinstance(obj, dict):
            items = list(obj.items())[:5]
            return "{" + ", ".join(
                f"{k}: {self._describe(v, depth - 1)}" for k, v in items
            ) + ("...}" if len(obj) > 5 else "}")
        if isinstance(obj, list):
            if not obj:
                return "[]"
            return f"[{self._describe(obj[0], depth - 1)}, ...({len(obj)})]"
        return type(obj).__name__

    @staticmethod
    def _reason_code_to_int(rc: Any) -> int:
        """Convert ReasonCode or int to int."""
        if isinstance(rc, int):
            return rc
        try:
            return int(rc.value) if hasattr(rc, "value") else int(rc)
        except (TypeError, ValueError, AttributeError):
            return -1

    def connect(self) -> bool:
        """Connect to BMW MQTT (blocking).

        Connection parameters:
        - MQTT v5
        - Clean session = True
        - GCID as client_id and username
        - id_token as password
        - one connection per account (GCID) at a time
        - TLS 1.3
        """
        try:
            # MQTT v5 with clean session
            self._client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id=self.gcid,
                transport="tcp",
                protocol=mqtt.MQTTv5,
                clean_session=None,  # MQTT v5: managed via properties
            )

            # MQTT v5 connect properties - clean start
            connect_properties = Properties(PacketTypes.CONNECT)
            connect_properties.SessionExpiryInterval = 0  # No persistent session

            # Auto-reconnect with backoff
            # BMW rate-limits rapid connection attempts (one-minute window)
            self._client.reconnect_delay_set(min_delay=30, max_delay=300)

            # TLS 1.3 (required by BMW)
            ssl_context = ssl.create_default_context()
            try:
                ssl_context.minimum_version = ssl.TLSVersion.TLSv1_3
            except (AttributeError, ValueError):
                _LOGGER.warning("TLS 1.3 not enforceable, using default")

            self._client.tls_set_context(ssl_context)

            # Credentials: GCID as username, id_token as password
            self._client.username_pw_set(self.gcid, self.id_token)

            # Callbacks
            self._client.on_connect = self._on_connect
            self._client.on_disconnect = self._on_disconnect
            self._client.on_message = self._on_message

            # Connect with MQTT v5 properties
            self._client.connect(
                BMW_MQTT_HOST,
                BMW_MQTT_PORT,
                keepalive=BMW_MQTT_KEEPALIVE,
                clean_start=True,
                properties=connect_properties,
            )
            self._client.loop_start()

            # Wait for connection
            start = time.time()
            while not self._connected and (time.time() - start) < 15:
                time.sleep(0.1)

            return self._connected

        except Exception as err:
            _LOGGER.error("Connect error: %s", err, exc_info=True)
            return False

    def disconnect(self) -> None:
        """Disconnect from MQTT."""
        if self._client:
            try:
                self._intentional_disconnect = True
                self._client.loop_stop()
                self._client.disconnect()
            except Exception as err:
                _LOGGER.warning("Disconnect error: %s", err)
            finally:
                self._client = None
                self._connected = False
                self._intentional_disconnect = False

    def reconnect(self) -> bool:
        """Reconnect to MQTT."""
        self.disconnect()
        time.sleep(2)
        return self.connect()

    @property
    def is_connected(self) -> bool:
        """Check if connected."""
        return self._connected
