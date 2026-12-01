"""Shared fixtures: a config entry, a fake BMW login and a fake MQTT stream."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bmw_ha_cardata_stream.api import BMWApi, BMWApiError
from custom_components.bmw_ha_cardata_stream.auth import BMWAuth
from custom_components.bmw_ha_cardata_stream.const import DOMAIN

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
    with patch("custom_components.bmw_ha_cardata_stream.coordinator.BMWStream", FakeStream):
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
            "vehicle_info": {VIN: {"brand": "BMW", "modelName": "i4 eDrive40"}},
        },
    )
    config_entry.add_to_hass(hass)
    return config_entry


class FakeApi:
    """Replaces the HTTP layer of BMWApi; answers like BMW's API description."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.containers: list[dict] = []
        self.telematic: dict = {}
        self.reject_container: str | None = None
        self.reject_all = False          # 403 for every container (no permission)
        self.telematic_error: Exception | None = None
        self.created = 0
        self.mappings: list | dict = []

    async def request(self, api, method, url, json_data=None, params=None):
        self.calls.append((method, url.split("bmwgroup.com")[-1], params, json_data))
        if url.endswith("/customers/containers") and method == "GET":
            return {"containers": self.containers}
        if url.endswith("/customers/containers") and method == "POST":
            self.created += 1
            new = {"containerId": f"C{self.created:012d}", "state": "ACTIVE", **json_data}
            self.containers.append(new)
            return new
        if "/customers/containers/" in url and method == "DELETE":
            self.containers = [c for c in self.containers if c["containerId"] != url.rsplit("/", 1)[1]]
            return None
        if url.endswith("/telematicData"):
            if self.telematic_error is not None:
                raise self.telematic_error
            if self.reject_all or params["containerId"] == self.reject_container:
                raise BMWApiError("API request failed: HTTP 403", status=403)
            return {"telematicData": self.telematic}
        if url.endswith("/mappings"):
            return self.mappings
        raise AssertionError(f"unexpected request {method} {url}")


@pytest.fixture
def api():
    fake = FakeApi()

    async def _request(self, method, url, json_data=None, params=None):
        return await fake.request(self, method, url, json_data, params)

    with patch.object(BMWApi, "_make_request", _request):
        yield fake
