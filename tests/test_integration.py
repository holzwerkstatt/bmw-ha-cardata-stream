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

import asyncio
from unittest.mock import patch

from custom_components.bmw_ha_cardata_stream.auth import BMWAuth, BMWAuthError, BMWAuthTransientError
from custom_components.bmw_ha_cardata_stream.api import BMWApi
from custom_components.bmw_ha_cardata_stream.const import DOMAIN
from custom_components.bmw_ha_cardata_stream.descriptors import CONTAINER_DESCRIPTORS, NO_ENTITY, NOT_IN_CATALOGUE
from custom_components.bmw_ha_cardata_stream.descriptors import descriptor_to_key

from .conftest import VIN, FakeLogin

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
    await hass.async_block_till_done(wait_background_tasks=True)
    assert fake.reconnects == 0                 # first miss: leave it to paho

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=10, seconds=2))
    await hass.async_block_till_done(wait_background_tasks=True)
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
        await hass.async_block_till_done(wait_background_tasks=True)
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


async def test_stopping_home_assistant_stops_the_stream(hass, entry, login, stream):
    """Home Assistant does not unload entries on stop; the stream must stop anyway.

    Otherwise paho keeps handing messages to a closed event loop.
    """
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    coordinator = await _setup(hass, entry)
    fake = stream.instances[-1]
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()

    assert not fake.connected
    assert coordinator.stream is None
    assert coordinator._watchdog_unsub is None
    assert coordinator._token_refresh_unsub is None


async def test_unload_after_stop_stays_quiet(hass, entry, login, stream, caplog):
    """The stop listener has fired; unloading must not try to remove it again."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    await _setup(hass, entry)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert "Unable to remove unknown job listener" not in caplog.text


async def test_unload_removes_the_stop_listener(hass, entry, login, stream):
    from unittest.mock import AsyncMock

    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    coordinator = await _setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    with patch.object(coordinator, "async_shutdown", AsyncMock()) as shutdown:
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
        await hass.async_block_till_done()
    shutdown.assert_not_awaited()


async def test_failed_platform_setup_stops_the_stream(hass, entry, login, stream):
    with patch.object(hass.config_entries, "async_forward_entry_setups",
                      side_effect=RuntimeError("platform broke")):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is not ConfigEntryState.LOADED
    assert not stream.instances[-1].connected
    assert entry.entry_id not in hass.data.get(DOMAIN, {})


async def test_stream_messages_after_shutdown_are_dropped(hass, entry, login, stream):
    coordinator = await _setup(hass, entry)
    await coordinator.async_shutdown()
    with patch.object(hass.loop, "call_soon_threadsafe") as call:
        coordinator._handle_stream_message(VIN, {SOC: {"value": 1}})
        assert coordinator._sync_token_refresh() is None
    call.assert_not_called()


async def test_stream_messages_tolerate_a_closed_loop(hass, entry, login, stream):
    coordinator = await _setup(hass, entry)
    with patch.object(hass.loop, "is_closed", return_value=True), \
         patch.object(hass.loop, "call_soon_threadsafe") as call:
        coordinator._handle_stream_message(VIN, {SOC: {"value": 1}})
    call.assert_not_called()

    # The loop closes between the check and the call
    with patch.object(hass.loop, "call_soon_threadsafe",
                      side_effect=RuntimeError("Event loop is closed")):
        coordinator._handle_stream_message(VIN, {SOC: {"value": 1}})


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


async def test_fetch_data_replaces_own_containers(hass, entry, login, stream, api):
    api.containers = [
        {"containerId": "OTHER00000001", "name": "evcc", "state": "ACTIVE"},
        {"containerId": "OLD0000000001", "name": "Home Assistant", "state": "ACTIVE"},
    ]
    api.telematic = {SOC: {"value": "55", "unit": "percent", "timestamp": None}}
    await _setup(hass, entry)

    # first use: a container left by an earlier installation is replaced,
    # somebody else's container is left alone
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()
    first = entry.data["container_id"]
    assert [c[:2] for c in api.calls][:3] == [
        ("GET", "/customers/containers"),
        ("DELETE", "/customers/containers/OLD0000000001"),
        ("POST", "/customers/containers"),
    ]
    assert {c["containerId"] for c in api.containers} == {"OTHER00000001", first}

    # BMW no longer accepts ours: it is deleted, one new container, no listing
    api.calls.clear()
    api.reject_container = first
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()
    assert entry.data["container_id"] not in (first, "OTHER00000001")
    assert [c[:2] for c in api.calls][:2] == [
        ("GET", f"/customers/vehicles/{VIN}/telematicData"),
        ("DELETE", f"/customers/containers/{first}"),
    ]
    assert [c[0] for c in api.calls] == ["GET", "DELETE", "POST", "GET"]
    assert float(_state(hass, "sensor", SOC).state) == 55

    # an update changed the key list: old container deleted, new one created
    api.calls.clear()
    api.reject_container = None
    second = entry.data["container_id"]
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "container_keys": "outdated"})
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()
    assert [c[:2] for c in api.calls][:2] == [
        ("DELETE", f"/customers/containers/{second}"),
        ("POST", "/customers/containers"),
    ]
    assert entry.data["container_id"] != second


async def test_catalogue_descriptors_of_other_models(hass, entry, login, stream):
    """Descriptors without a hand-written definition come from BMW's catalogue."""
    tire_temp = "vehicle.chassis.axle.row1.wheel.left.tire.temperature"
    fuel = "vehicle.drivetrain.fuelSystem.remainingFuel"
    plugged = "vehicle.powertrain.tractionBattery.charging.port.anyPosition.isPlugged"
    flap = "vehicle.body.flap.isLocked"
    engine = "vehicle.drivetrain.engine.isActive"
    await _setup(hass, entry)
    await _send(hass, stream, {tire_temp: 21, fuel: 37.5, plugged: True,
                               flap: "FLAP_UNLOCKED", engine: "INVALID",
                               "vehicle.status.checkControlMessages": [{"id": 1}, {"id": 2}]})

    temp = _state(hass, "sensor", tire_temp)
    assert float(temp.state) == 21 and temp.attributes["unit_of_measurement"] == "°C"
    assert float(_state(hass, "sensor", fuel).state) == 37.5
    assert _state(hass, "binary_sensor", plugged).state == "on"
    assert _state(hass, "binary_sensor", flap).state == "off"
    assert _state(hass, "binary_sensor", engine).state == "unknown"
    assert _state(hass, "sensor", "vehicle.status.checkControlMessages").state == "2"


async def test_unknown_descriptor_gets_an_entity(hass, entry, login, stream):
    """Something BMW adds later shows up without an update, also after a restart."""
    new = "vehicle.future.someNewValue"
    flag = "vehicle.future.isSomething"
    await _setup(hass, entry)
    await _send(hass, stream, {new: "x" * 300, flag: True})

    assert len(_state(hass, "sensor", new).state) == 255            # HA's limit
    assert _state(hass, "binary_sensor", flag).state == "on"
    assert entry.data["extra_descriptors"] == {new: "sensor", flag: "binary_sensor"}
    assert entry.state is ConfigEntryState.LOADED                   # storing it does not reload

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    await _setup(hass, entry)
    assert _state(hass, "sensor", new) is not None                  # entity is back


def test_every_catalogue_descriptor_has_a_definition():
    from custom_components.bmw_ha_cardata_stream.catalogue import CATALOGUE
    from custom_components.bmw_ha_cardata_stream.descriptors import DESCRIPTOR_MAP, NO_ENTITY, descriptor_to_key

    missing = [d for d in CATALOGUE if d not in DESCRIPTOR_MAP and d not in NO_ENTITY]
    assert not missing
    keys = [descriptor_to_key(d) for d in DESCRIPTOR_MAP]
    assert len(keys) == len(set(keys))                              # unique ids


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


async def test_refused_container_is_replaced_only_once(hass, entry, login, stream, api):
    """403 for every container (API not enabled): no endless new containers."""
    second_vin = "WBA00000000000002"
    info = {"brand": "BMW", "modelName": "iX1"}
    hass.config_entries.async_update_entry(entry, data={
        **entry.data, "vins": [VIN, second_vin],
        "vehicle_info": {**entry.data["vehicle_info"], second_vin: info}})
    await _setup(hass, entry)
    api.reject_all = True

    for _ in range(3):
        await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
        await hass.async_block_till_done()

    # one container at a time on BMW's side, at most one new one per call
    # (before: one per vehicle and call, the rejected ones never deleted)
    assert len(api.containers) == 1
    assert api.created == 1 + 3          # first use + one replacement per call
    telematic = [c for c in api.calls if c[1].endswith("/telematicData")]
    assert len(telematic) == 3 * 3       # per call: VIN1, VIN1 retry, VIN2


async def test_fetch_data_survives_refused_login(hass, entry, login, stream, api):
    await _setup(hass, entry)
    api.telematic_error = BMWAuthError("Unauthorized")

    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)   # no exception
    await hass.async_block_till_done()
    telematic = [c for c in api.calls if c[1].endswith("/telematicData")]
    assert len(telematic) == 1
    assert entry.state is ConfigEntryState.LOADED


async def test_no_entity_descriptors_stay_without_entity(hass, entry, login, stream, api):
    image = "vehicle.look.image"
    sessions = "vehicle.powertrain.electric.battery.charging.history.sessionsList"
    assert image in NO_ENTITY and sessions in NO_ENTITY
    assert not NO_ENTITY & set(CONTAINER_DESCRIPTORS)

    await _setup(hass, entry)
    api.telematic = {
        image: {"value": "iVBORw0KGgo" * 100, "unit": None, "timestamp": None},
        SOC: {"value": "70", "unit": "percent", "timestamp": None},
    }
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await _send(hass, stream, {sessions: [{"id": 1}]})

    registry = er.async_get(hass)
    for descriptor in (image, sessions):
        unique_id = f"{VIN}_{descriptor_to_key(descriptor)}"
        assert registry.async_get_entity_id("sensor", DOMAIN, unique_id) is None
    assert "extra_descriptors" not in entry.data or image not in entry.data["extra_descriptors"]
    assert float(_state(hass, "sensor", SOC).state) == 70


async def test_leftovers_of_1_3_0_are_removed(hass, entry, login, stream):
    image = "vehicle.look.image"
    other = "vehicle.future.someNewValue"
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "extra_descriptors": {image: "sensor", other: "sensor"}})
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor", DOMAIN, f"{VIN}_{descriptor_to_key(image)}", config_entry=entry)

    await _setup(hass, entry)

    assert registry.async_get(old.entity_id) is None
    assert entry.data["extra_descriptors"] == {other: "sensor"}


async def test_concurrent_refreshes_send_one_request():
    """BMW rotates the refresh token: a second request with the old one would fail."""
    auth = BMWAuth(session=None, client_id="x")
    auth.refresh_token = "refresh0"
    requests: list[str] = []

    async def _request(self, refresh_token=None):
        used = self.refresh_token
        requests.append(used)
        await asyncio.sleep(0.01)
        if used in requests[:-1]:
            raise BMWAuthError("invalid_grant")      # already used once
        n = len(requests)
        self._store_tokens({"access_token": f"a{n}", "id_token": f"i{n}",
                            "refresh_token": f"refresh{n}", "expires_in": 3600})

    with patch.object(BMWAuth, "_request_new_tokens", _request):
        await asyncio.gather(
            auth.refresh_access_token(),     # scheduled refresh
            auth.ensure_token_valid(),       # watchdog
            auth.ensure_token_valid(),       # fetch_data
        )
        assert requests == ["refresh0"]
        assert auth.refresh_token == "refresh1"

        await auth.refresh_access_token()    # a later refresh still runs
        assert requests == ["refresh0", "refresh1"]


async def test_logs_do_not_contain_the_vin(hass, entry, login, stream, api, caplog):
    """Users post debug logs in public issues: no VIN or account id, any level."""
    import logging

    caplog.set_level(logging.DEBUG, logger="custom_components.bmw_ha_cardata_stream")
    api.telematic = {SOC: {"value": "70", "unit": "percent", "timestamp": None}}
    await _setup(hass, entry)
    await _send(hass, stream, {POWER: 7.2, DOOR: False})
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()

    messages = [r.getMessage() for r in caplog.records]
    assert any("…0001" in m for m in messages)          # still recognisable
    assert not [m for m in messages if VIN in m or "gcid-1" in m]


def test_stream_debug_log_hides_vin_account_and_position(caplog):
    """The raw MQTT message carries VIN, account id and GPS position."""
    import json
    import logging
    from types import SimpleNamespace

    from custom_components.bmw_ha_cardata_stream.stream import BMWStream

    gcid = "0123abcd-gcid-4567-89ef"
    received = []
    client = BMWStream(gcid, "token", lambda vin, data: received.append(vin), vins=[VIN])
    payload = {
        "vin": VIN,
        "data": {
            LAT: {"value": 48.137431, "timestamp": "2026-12-01T08:00:00Z"},
            LON: {"value": 11.575491, "timestamp": "2026-12-01T08:00:00Z"},
            POWER: {"value": 7.2, "timestamp": "2026-12-01T08:00:00Z"},
        },
    }
    caplog.set_level(logging.DEBUG, logger="custom_components.bmw_ha_cardata_stream")
    for raw in (json.dumps(payload), f"not json {VIN} {gcid}"):
        msg = SimpleNamespace(topic=f"{gcid}/{VIN}", payload=raw.encode())
        client._on_message(None, None, msg)

    assert received == [VIN]                             # data still delivered
    log = "\n".join(r.getMessage() for r in caplog.records)
    assert "7.2" in log                                  # values still logged
    for secret in (VIN, gcid, "48.137", "11.575"):
        assert secret not in log, secret


def test_redact():
    from custom_components.bmw_ha_cardata_stream.helpers import is_location, redact

    assert redact(f"gcid-12345/{VIN}", "gcid-12345") == "…2345/…0001"
    assert redact("WBA7U2C08NG123456 ok") == "…3456 ok"  # unknown VIN by its shape
    assert redact("vehicle.isMoving") == "vehicle.isMoving"
    assert is_location(LAT) and not is_location(POWER)


def test_mask():
    from custom_components.bmw_ha_cardata_stream.helpers import mask, mask_all

    assert mask(VIN) == "…0001"
    assert mask(None) == "…" and mask("abc") == "…"
    assert mask_all([VIN, "WBA00000000000002"]) == "…0001, …0002"


def test_driver_side_names_do_not_assume_left_hand_drive():
    """BMW keys say driver/passenger; on right-hand drive cars that is not left/right."""
    from custom_components.bmw_ha_cardata_stream.descriptors import DESCRIPTOR_MAP

    for descriptor, meta in DESCRIPTOR_MAP.items():
        if ".driver" in descriptor or ".passenger" in descriptor:
            assert "Left" not in meta.name and "Right" not in meta.name, descriptor


async def test_renamed_sensor_keeps_its_entity_id(hass, entry, login, stream):
    """A new name changes only what is shown; automations keep working."""
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "binary_sensor", DOMAIN, f"{VIN}_{descriptor_to_key(DOOR)}",
        config_entry=entry, suggested_object_id="bmw_i4_edrive40_door_front_left")

    await _setup(hass, entry)
    await _send(hass, stream, {DOOR: True})

    state = _state(hass, "binary_sensor", DOOR)
    assert state.entity_id == old.entity_id == "binary_sensor.bmw_i4_edrive40_door_front_left"
    assert state.attributes["friendly_name"].endswith("Door Driver Front")


def test_display_name_is_unique_and_consistent():
    """HACS and Home Assistant show the same name, not the plain "BMW CarData"
    that another integration in the HACS catalogue already uses."""
    import json
    from pathlib import Path

    root = Path(__file__).parent.parent
    hacs = json.loads((root / "hacs.json").read_text())["name"]
    manifest = json.loads(
        (root / "custom_components" / DOMAIN / "manifest.json").read_text())["name"]
    assert hacs == manifest == "BMW CarData Stream"


def test_setup_dialog_links_to_the_mybmw_portal():
    """The dialog link must open a page; bmw-cardata.bmwgroup.com made browsers
    download a file instead."""
    import json
    from pathlib import Path

    from custom_components.bmw_ha_cardata_stream import config_flow
    from custom_components.bmw_ha_cardata_stream.const import BMW_PORTAL_URL

    assert BMW_PORTAL_URL.startswith("https://www.bmw.de/")
    source = Path(config_flow.__file__).read_text()
    assert "bmw-cardata.bmwgroup.com" not in source
    assert '"portal_url": BMW_PORTAL_URL' in source
    base = Path(config_flow.__file__).parent
    for name in ("strings.json", "translations/de.json", "translations/en.json"):
        text = json.loads((base / name).read_text())["config"]["step"]["user"]["description"]
        assert "{portal_url}" in text and "BMW CarData" in text
