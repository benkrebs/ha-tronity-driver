"""Reading vehicle data from the recorder."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.tronity_driver.places import place_for_state, zone_place
from custom_components.tronity_driver.recorder_data import async_tracker_at, async_vehicle_series


async def test_vehicle_series_and_tracker(hass: HomeAssistant, freezer: Any) -> None:
    start = dt_util.utcnow() - timedelta(seconds=1)
    hass.states.async_set("binary_sensor.x3_charging", "off")
    hass.states.async_set("sensor.x3_soc", "20")
    hass.states.async_set("device_tracker.x3", "home", {"latitude": 48.1, "longitude": 11.8})
    await async_wait_recording_done(hass)
    freezer.tick(timedelta(minutes=10))
    hass.states.async_set("binary_sensor.x3_charging", "on")
    hass.states.async_set("sensor.x3_soc", "unavailable")
    await async_wait_recording_done(hass)
    freezer.tick(timedelta(minutes=50))
    hass.states.async_set("binary_sensor.x3_charging", "unavailable")
    hass.states.async_set("sensor.x3_soc", "35")
    hass.states.async_set("device_tracker.x3", "not_home", {"latitude": 48.5, "longitude": 11.0})
    await async_wait_recording_done(hass)
    end = dt_util.utcnow() + timedelta(seconds=1)

    charging, soc, states_start = await async_vehicle_series(
        hass, charging_entity="binary_sensor.x3_charging", soc_entity="sensor.x3_soc", start=start, end=end
    )
    assert [state for _, state in charging] == [False, True, None]
    assert [level for _, level in soc] == [20.0, 35.0]
    assert states_start >= start

    state, lat, lon = await async_tracker_at(hass, "device_tracker.x3", start + timedelta(minutes=5))
    assert (state, lat, lon) == ("home", 48.1, 11.8)
    assert await async_tracker_at(hass, "device_tracker.none", start) == (None, None, None)


def test_places() -> None:
    zones = [
        {"id": "home", "name": "Zuhause", "latitude": 48.1, "longitude": 11.8, "radius": 100},
        {"id": "work", "name": "Arbeit", "latitude": 48.2, "longitude": 11.57, "radius": 300},
    ]
    assert place_for_state(zones, "home", None, None) == "home"
    assert place_for_state(zones, "Arbeit", None, None) == "work"
    assert place_for_state(zones, "not_home", 48.2001, 11.5701) == "work"
    assert place_for_state(zones, "not_home", 50.0, 10.0) is None
    assert place_for_state(zones, None, None, None) is None
    assert zone_place("zone.home") == "home"
    assert zone_place("zone.garage") == "garage"
    assert zone_place(None) == "home"
