"""Live charging state of charge points."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.tronity_driver.const import DOMAIN

from .conftest import ENERGY_ENTITY, VIN, charge_point_subentry, vehicle_subentry

POWER_ENTITY = "sensor.wallbox_power"


def _state(hass: HomeAssistant, domain: str, unique_id: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)
    assert entity_id, unique_id
    state = hass.states.get(entity_id)
    assert state is not None
    return state.state


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    with patch(
        "custom_components.tronity_driver.reconciliation.async_meter_readings",
        return_value=([], "state"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize(
    "subentries", [[charge_point_subentry(), vehicle_subentry(charging_entity="binary_sensor.x3_charging")]]
)
async def test_meter_only_session(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen: Any,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    kwh = {"unit_of_measurement": "kWh"}
    hass.states.async_set(ENERGY_ENTITY, "100.0", kwh)
    hass.states.async_set("device_tracker.x3", "home")
    hass.states.async_set("binary_sensor.x3_charging", "on")
    await _setup(hass, config_entry)
    assert _state(hass, "binary_sensor", "cp_cp1_charging") == "off"

    for value in ("100.04", "100.08"):
        frozen.tick(timedelta(minutes=1))
        hass.states.async_set(ENERGY_ENTITY, value, kwh)
        await hass.async_block_till_done()

    assert _state(hass, "binary_sensor", "cp_cp1_charging") == "on"
    assert float(_state(hass, "sensor", "cp_cp1_session_energy")) == pytest.approx(0.08)
    assert _state(hass, "sensor", "cp_cp1_session_vehicle") == "X3"
    assert _state(hass, "binary_sensor", f"{VIN}_home_charging") == "on"
    assert _state(hass, "sensor", f"{VIN}_home_charging_state") == "charging"

    reconciliation = config_entry.runtime_data.reconciliation
    with patch.object(reconciliation, "async_request_refresh") as refresh:
        frozen.tick(timedelta(minutes=25))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert _state(hass, "binary_sensor", "cp_cp1_charging") == "off"
        assert _state(hass, "binary_sensor", f"{VIN}_home_charging") == "off"
        frozen.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        refresh.assert_awaited()


@pytest.mark.parametrize(
    "subentries",
    [
        [
            charge_point_subentry(power_entity=POWER_ENTITY),
            vehicle_subentry(charging_entity="binary_sensor.x3_charging"),
        ]
    ],
)
async def test_power_session(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen: Any,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    kwh = {"unit_of_measurement": "kWh"}
    watt = {"unit_of_measurement": "W"}
    hass.states.async_set(ENERGY_ENTITY, "50.0", kwh)
    hass.states.async_set(POWER_ENTITY, "0", watt)
    hass.states.async_set("device_tracker.x3", "not_home")
    hass.states.async_set("binary_sensor.x3_charging", "on")
    await _setup(hass, config_entry)

    hass.states.async_set(POWER_ENTITY, "2.3", {"unit_of_measurement": "kW"})
    await hass.async_block_till_done()
    assert _state(hass, "binary_sensor", "cp_cp1_charging") == "on"
    # only candidate is away → not attributed
    assert _state(hass, "sensor", "cp_cp1_session_vehicle") == "unknown"
    hass.states.async_set("device_tracker.x3", "home")
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "cp_cp1_session_vehicle") == "X3"

    frozen.tick(timedelta(minutes=30))
    hass.states.async_set(ENERGY_ENTITY, "51.15", kwh)
    await hass.async_block_till_done()
    assert float(_state(hass, "sensor", "cp_cp1_session_energy")) == pytest.approx(1.15)

    hass.states.async_set(POWER_ENTITY, "3", watt)
    await hass.async_block_till_done()
    frozen.tick(timedelta(minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, "binary_sensor", "cp_cp1_charging") == "on"  # pause shorter than max gap
    frozen.tick(timedelta(minutes=15))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, "binary_sensor", "cp_cp1_charging") == "off"


async def test_zone_by_name_and_coordinates(hass: HomeAssistant) -> None:
    from custom_components.tronity_driver.recorder_data import current_signals, in_zone

    hass.states.async_set(
        "zone.home", "0", {"latitude": 48.1, "longitude": 11.8, "radius": 50, "friendly_name": "Home"}
    )
    hass.states.async_set(
        "zone.work", "0", {"latitude": 48.2, "longitude": 11.57, "radius": 100, "friendly_name": "Büro"}
    )
    hass.states.async_set("device_tracker.a", "home")
    hass.states.async_set("device_tracker.b", "not_home", {"latitude": 48.10003, "longitude": 11.80002})
    hass.states.async_set("device_tracker.c", "not_home", {"latitude": 48.2, "longitude": 11.8})
    hass.states.async_set("device_tracker.d", "Büro")
    hass.states.async_set("device_tracker.e", "unavailable")
    assert in_zone(hass, "zone.home", hass.states.get("device_tracker.a")) is True
    assert in_zone(hass, "zone.home", hass.states.get("device_tracker.b")) is True
    assert in_zone(hass, "zone.home", hass.states.get("device_tracker.c")) is False
    assert in_zone(hass, "zone.work", hass.states.get("device_tracker.d")) is True
    assert in_zone(hass, "zone.home", hass.states.get("device_tracker.e")) is None
    hass.states.async_set("binary_sensor.charging", "on")
    signals = current_signals(
        hass, zone="zone.home", location_entity="device_tracker.c", charging_entity="binary_sensor.charging"
    )
    assert (signals.zone, signals.charging) == (0.0, 1.0)
