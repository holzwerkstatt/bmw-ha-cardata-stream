"""Stream connect/disconnect logging and keepalive (no network)."""
from __future__ import annotations

import itertools
import logging
from unittest.mock import patch

from paho.mqtt.client import DisconnectFlags
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode

from custom_components.bmw_ha_cardata_stream import stream as stream_mod
from custom_components.bmw_ha_cardata_stream.const import BMW_MQTT_KEEPALIVE
from custom_components.bmw_ha_cardata_stream.stream import BMWStream, describe_properties

GCID = "00000000-0000-0000-0000-000000000000"   # made up


class _Client:
    """Records what BMWStream asks of paho."""

    def __init__(self, *args, **kwargs):
        self.connect_kwargs = None

    def reconnect_delay_set(self, **kwargs): ...
    def tls_set_context(self, ctx): ...
    def username_pw_set(self, user, password): ...
    def loop_start(self): ...
    def subscribe(self, topic, qos=0):
        return 0, 1

    def connect(self, host, port, **kwargs):
        self.connect_kwargs = kwargs


def _stream():
    return BMWStream(GCID, "token", lambda vin, data: None, vins=["WBA00000000000001"])


def test_connect_uses_configured_keepalive():
    s = _stream()
    with patch.object(stream_mod.mqtt, "Client", _Client), \
         patch.object(stream_mod.time, "sleep"), \
         patch.object(stream_mod.time, "time", side_effect=itertools.count(0, 100)):
        s.connect()
    assert s._client.connect_kwargs["keepalive"] == BMW_MQTT_KEEPALIVE


def test_describe_properties_lists_only_set_values():
    assert describe_properties(None) == "-"
    assert describe_properties(Properties(PacketTypes.CONNACK)) == "-"
    props = Properties(PacketTypes.CONNACK)
    props.ServerKeepAlive = 30
    props.TopicAliasMaximum = 10
    assert describe_properties(props) == "ServerKeepAlive=30, TopicAliasMaximum=10"


def test_disconnect_log_says_who_closed_and_after_how_long(caplog):
    s = _stream()
    client = _Client()
    with patch.object(stream_mod.time, "monotonic", return_value=1000.0):
        s._on_connect(client, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)
    caplog.set_level(logging.WARNING)
    with patch.object(stream_mod.time, "monotonic", return_value=1060.2):
        s._on_disconnect(
            client, None, DisconnectFlags(is_disconnect_packet_from_server=False),
            ReasonCode(PacketTypes.DISCONNECT, "Unspecified error"), None,
        )
    msg = caplog.records[-1].getMessage()
    assert "from_server=False" in msg
    assert "after=60.2s" in msg
    assert GCID not in msg


def test_connect_log_shows_server_properties_without_gcid(caplog):
    s = _stream()
    props = Properties(PacketTypes.CONNACK)
    props.ServerKeepAlive = 30
    caplog.set_level(logging.INFO)
    s._on_connect(_Client(), None, None, ReasonCode(PacketTypes.CONNACK, "Success"), props)
    msg = next(r.getMessage() for r in caplog.records if "Connected to BMW" in r.getMessage())
    assert f"keepalive={BMW_MQTT_KEEPALIVE}s" in msg
    assert "ServerKeepAlive=30" in msg
    assert GCID not in msg


def test_disconnect_after_failed_reconnect_has_no_duration(caplog):
    s = _stream()
    client = _Client()
    with patch.object(stream_mod.time, "monotonic", return_value=1000.0):
        s._on_connect(client, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)
    caplog.set_level(logging.WARNING)
    flags = DisconnectFlags(is_disconnect_packet_from_server=False)
    rc = ReasonCode(PacketTypes.DISCONNECT, "Unspecified error")
    with patch.object(stream_mod.time, "monotonic", return_value=1060.0):
        s._on_disconnect(client, None, flags, rc, None)
    # paho reconnects, the attempt never gets a CONNACK and drops again
    with patch.object(stream_mod.time, "monotonic", return_value=1200.0):
        s._on_disconnect(client, None, flags, rc, None)
    assert "after=?" in caplog.records[-1].getMessage()


def test_server_text_properties_are_redacted():
    vin = "WBA00000000000001"
    props = Properties(PacketTypes.DISCONNECT)
    props.ReasonString = f"client {GCID} not allowed for {vin}"
    text = describe_properties(props, GCID)
    assert GCID not in text
    assert vin not in text
    assert "ReasonString=client" in text
