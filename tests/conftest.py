"""Shared fixtures: a config entry, a fake BMW login and a fake MQTT stream."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bmw_cardata.auth import BMWAuth
from custom_components.bmw_cardata.const import DOMAIN

VIN = "WBA00000000000001"   # made up


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    yield


class FakeStream:
    """Stands in for BMWStream; records what the coordinator does with it."""

    instances: list["FakeStream"] = []
    connect_result = True

    def __init__(self, gcid, id_token, on_message_callback,
                 on_reconnect_needed=None, vins=None):
        self.gcid = gcid
        self.id_token = id_token
        self.on_message = on_message_callback
        self.connected = False
        self.tokens: list[str] = []
        self.reconnects = 0
        FakeStream.instances.append(self)

    def connect(self):
        self.connected = FakeStream.connect_result
        return self.connected

    def reconnect(self):
        self.reconnects += 1
        return self.connect()

    def disconnect(self):
        self.connected = False

    def update_token(self, id_token):
        self.tokens.append(id_token)
        self.id_token = id_token

    @property
    def is_connected(self):
        return self.connected


class FakeLogin:
    """Replaces the token refresh; counts calls and can be told to fail."""

    def __init__(self):
        self.calls = 0
        self.error: Exception | None = None

    async def refresh(self, auth: BMWAuth, refresh_token=None):
        self.calls += 1
        if self.error is not None:
            raise self.error
        auth._store_tokens({
            "access_token": f"access{self.calls}",
            "id_token": f"id{self.calls}",
            "refresh_token": f"refresh{self.calls}",   # BMW rotates it
            "gcid": "gcid-1",
            "expires_in": 3600,
        })
        return True


@pytest.fixture
def login():
    fake = FakeLogin()

    async def _refresh(self, refresh_token=None):
        return await fake.refresh(self, refresh_token)

    with patch.object(BMWAuth, "refresh_access_token", _refresh):
        yield fake


@pytest.fixture
def stream():
    FakeStream.instances = []
    FakeStream.connect_result = True
    with patch("custom_components.bmw_cardata.coordinator.BMWStream", FakeStream):
        yield FakeStream


@pytest.fixture
def entry(hass):
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="gcid-1",
        data={
            "client_id": "12345678-1234-1234-1234-123456789012",
            "refresh_token": "refresh0",
            "gcid": "gcid-1",
            "vins": [VIN],
            "vehicle_info": {VIN: {"brand": "BMW", "model": "i4"}},
        },
    )
    config_entry.add_to_hass(hass)
    return config_entry
