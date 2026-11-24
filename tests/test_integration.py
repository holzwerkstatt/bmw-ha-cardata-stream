"""Behaviour of the integration inside a real Home Assistant test instance."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    mock_restore_cache,
)

from custom_components.bmw_cardata.auth import BMWAuthError, BMWAuthTransientError
from custom_components.bmw_cardata.api import BMWApi
from custom_components.bmw_cardata.const import DOMAIN
from custom_components.bmw_cardata.descriptors import CONTAINER_DESCRIPTORS, NOT_IN_CATALOGUE
from custom_components.bmw_cardata.descriptors import descriptor_to_key

from .conftest import VIN

LAT = "vehicle.cabin.infotainment.navigation.currentLocation.latitude"
LON = "vehicle.cabin.infotainment.navigation.currentLocation.longitude"
TIRE = "vehicle.chassis.axle.row1.wheel.left.tire.pressure"
TARGET_TIME = "vehicle.powertrain.electric.battery.charging.targetCompletionTime"
DOOR = "vehicle.cabin.door.row1.driver.isOpen"
POWER = "vehicle.powertrain.electric.battery.charging.power"
MOVING = "vehicle.isMoving"
SOC = "vehicle.drivetrain.batteryManagement.header"


async def _setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN][entry.entry_id]


async def _send(hass, stream, data):
    """Deliver a stream message the way paho does: from another thread."""
    msg = {k: {"value": v, "timestamp": "2026-05-04T16:00:00Z"} for k, v in data.items()}
    await hass.async_add_executor_job(stream.instances[-1].on_message, VIN, msg)
    await hass.async_block_till_done()


def _state(hass, platform, descriptor):
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{VIN}_{descriptor_to_key(descriptor)}")
    assert entity_id, f"no {platform} for {descriptor}"
    return hass.states.get(entity_id)


async def test_setup_and_values(hass, entry, login, stream):
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert stream.instances[-1].connected

    await _send(hass, stream, {TIRE: 253, TARGET_TIME: "2026-05-04T18:00:00Z",
                               DOOR: "true", "vehicle.unknown.thing": 1})

    assert float(_state(hass, "sensor", TIRE).state) == 2.53        # kPa -> bar, rounded
    target = _state(hass, "sensor", TARGET_TIME).state              # no ValueError
    assert dt_util.parse_datetime(target) == datetime(2026, 5, 4, 18, 0, tzinfo=timezone.utc)
    assert _state(hass, "binary_sensor", DOOR).state == "on"       # text instead of bool

    await _send(hass, stream, {DOOR: False})
    assert _state(hass, "binary_sensor", DOOR).state == "off"


async def test_token_refresh_does_not_reload(hass, entry, login, stream):
    coordinator = await _setup(hass, entry)
    first_stream = stream.instances[-1]
    calls = login.calls

    await coordinator.auth.refresh_access_token()
    await hass.async_block_till_done()

    assert login.calls == calls + 1
    assert entry.data["refresh_token"] == f"refresh{login.calls}"   # persisted
    assert first_stream.tokens == [f"id{login.calls}"]              # handed to the stream
    assert len(stream.instances) == 1                               # no reload, no new stream
    assert hass.data[DOMAIN][entry.entry_id] is coordinator
    assert entry.state is ConfigEntryState.LOADED


async def test_network_error_at_start_is_retried(hass, entry, login, stream):
    login.error = BMWAuthTransientError("Network error")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)   # no reauth


async def test_invalid_token_asks_for_login(hass, entry, login, stream):
    login.error = BMWAuthError("Refresh token expired or invalid.")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]


async def test_watchdog_brings_stream_back(hass, entry, login, stream):
    await _setup(hass, entry)
    fake = stream.instances[-1]
    fake.connected = False                      # paho gave up

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5, seconds=1))
    await hass.async_block_till_done()
    assert fake.reconnects == 0                 # first miss: leave it to paho

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=10, seconds=2))
    await hass.async_block_till_done()
    assert fake.reconnects == 1
    assert fake.connected


async def test_watchdog_starts_stream_that_failed_at_setup(hass, entry, login, stream):
    stream.connect_result = False
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED       # setup must not fail
    fake = stream.instances[-1]
    assert not fake.connected

    stream.connect_result = True
    for minutes in (5, 10):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=minutes, seconds=minutes))
        await hass.async_block_till_done()
    assert fake.connected


async def test_position_survives_restart(hass, entry, login, stream):
    await _setup(hass, entry)
    await _send(hass, stream, {LAT: 48.1, LON: 11.5})
    tracker_id = er.async_get(hass).async_get_entity_id(
        "device_tracker", DOMAIN, f"{VIN}_location")
    before = hass.states.get(tracker_id)
    assert before.attributes["latitude"] == 48.1

    # restart: unload, then set up again with only the stored state
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    mock_restore_cache(hass, [State(tracker_id, before.state, before.attributes)])
    await _setup(hass, entry)

    after = hass.states.get(tracker_id)
    assert after.attributes["latitude"] == 48.1
    assert after.attributes["longitude"] == 11.5

    await _send(hass, stream, {LAT: 50.0, LON: 8.0})       # fresh data wins
    assert hass.states.get(tracker_id).attributes["latitude"] == 50.0


async def test_unload_stops_everything(hass, entry, login, stream):
    coordinator = await _setup(hass, entry)
    fake = stream.instances[-1]
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert not fake.connected
    assert coordinator._watchdog_unsub is None
    assert coordinator._token_refresh_unsub is None
    assert not hass.services.has_service(DOMAIN, "fetch_data")


async def test_device_is_named_after_bmw_model_name(hass, entry, login, stream):
    await _setup(hass, entry)
    await _send(hass, stream, {SOC: 80})
    assert _state(hass, "sensor", SOC).entity_id.startswith("sensor.bmw_i4_edrive40_")


async def test_stream_units_and_text_booleans(hass, entry, login, stream):
    await _setup(hass, entry)
    await _send(hass, stream, {POWER: 11000, MOVING: "ASN_isTrue"})
    assert float(_state(hass, "sensor", POWER).state) == 11.0       # W -> kW
    assert _state(hass, "binary_sensor", MOVING).state == "on"

    msg = {POWER: {"value": 7.4, "unit": "kW"}, MOVING: {"value": "ASN_isFalse"}}
    await hass.async_add_executor_job(stream.instances[-1].on_message, VIN, msg)
    await hass.async_block_till_done()
    assert float(_state(hass, "sensor", POWER).state) == 7.4        # already kW
    assert _state(hass, "binary_sensor", MOVING).state == "off"


async def test_fetch_data_uses_a_container(hass, entry, login, stream, api):
    await _setup(hass, entry)
    await _send(hass, stream, {SOC: 80})
    api.telematic = {
        TIRE: {"value": "253", "unit": "kPa", "timestamp": "2026-05-04T16:00:00.000Z"},
        POWER: {"value": "11000", "unit": "W", "timestamp": "2026-05-04T16:00:00.000Z"},
        DOOR: {"value": "true", "unit": None, "timestamp": "2026-05-04T16:00:00.000Z"},
        SOC: {"value": None, "unit": "percent", "timestamp": None},      # no value: keep 80
        "vehicle.vehicle.avgSpeed": {"value": "INVALID", "unit": "km/h", "timestamp": None},
    }

    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()

    methods = [(m, u) for m, u, _p, _j in api.calls]
    assert methods == [
        ("GET", "/customers/containers"),
        ("POST", "/customers/containers"),
        ("GET", f"/customers/vehicles/{VIN}/telematicData"),
    ]
    created = api.calls[1][3]
    assert created["technicalDescriptors"] == CONTAINER_DESCRIPTORS
    assert not NOT_IN_CATALOGUE & set(created["technicalDescriptors"])
    container_id = api.containers[0]["containerId"]
    assert api.calls[2][2] == {"containerId": container_id}
    assert entry.data["container_id"] == container_id
    assert entry.state is ConfigEntryState.LOADED

    assert float(_state(hass, "sensor", TIRE).state) == 2.53         # text, kPa -> bar
    assert float(_state(hass, "sensor", POWER).state) == 11.0        # text, W -> kW
    assert _state(hass, "binary_sensor", DOOR).state == "on"
    assert float(_state(hass, "sensor", SOC).state) == 80            # not overwritten
    assert _state(hass, "sensor", "vehicle.vehicle.avgSpeed").state == "unknown"

    # second call: the stored container is reused, one request per vehicle
    api.calls.clear()
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    assert [(m, u) for m, u, _p, _j in api.calls] == [
        ("GET", f"/customers/vehicles/{VIN}/telematicData")]


async def test_fetch_data_reuses_and_replaces_containers(hass, entry, login, stream, api):
    api.containers = [
        {"containerId": "OTHER00000001", "name": "evcc", "state": "ACTIVE"},
        {"containerId": "OLD0000000001", "name": "Home Assistant", "state": "ACTIVE"},
    ]
    api.telematic = {SOC: {"value": "55", "unit": "percent", "timestamp": None}}
    await _setup(hass, entry)

    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()
    assert entry.data["container_id"] == "OLD0000000001"            # found, not created
    assert not [c for c in api.calls if c[0] == "POST"]

    api.reject_container = "OLD0000000001"                          # deleted at BMW
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()
    assert entry.data["container_id"] not in ("OLD0000000001", "OTHER00000001")
    assert len([c for c in api.calls if c[0] == "POST"]) == 1
    assert float(_state(hass, "sensor", SOC).state) == 55


async def test_only_primary_vehicles_are_set_up(hass, api):
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    client = BMWApi(async_get_clientsession(hass), None)
    api.mappings = [
        {"vin": "WBA00000000000001", "mappingType": "PRIMARY"},
        {"vin": "WBA00000000000002", "mappingType": "SECONDARY"},
        {"vin": "WBA00000000000003"},                               # model without co-users
    ]
    assert await client.get_primary_vins() == ["WBA00000000000001", "WBA00000000000003"]

    api.mappings = {"vin": "WBA00000000000001", "mappingType": "PRIMARY"}   # single object
    assert await client.get_primary_vins() == ["WBA00000000000001"]
