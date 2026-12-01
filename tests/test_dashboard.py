"""Dashboard websocket API, card and long-term data retention."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.tronity_driver.const import DOMAIN
from custom_components.tronity_driver.history import archive

from .conftest import ENERGY_ENTITY, VIN, charge_point_subentry, vehicle_subentry

BOTH = [[charge_point_subentry(), vehicle_subentry()]]


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set(ENERGY_ENTITY, "1058.5", {"unit_of_measurement": "kWh"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def _dashboard(hass_ws_client: Any, hass: HomeAssistant, **kwargs: Any) -> dict[str, Any]:
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/dashboard", **kwargs})
    response = await client.receive_json()
    assert response["success"], response
    return response["result"]


@pytest.mark.parametrize("subentries", BOTH)
async def test_dashboard(
    hass: HomeAssistant,
    frozen: Any,
    meter: None,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_ws_client: Any,
    hass_client: Any,
) -> None:
    hass.states.async_set(
        "zone.work", "0", {"latitude": 48.2, "longitude": 11.57, "radius": 300, "friendly_name": "Arbeit"}
    )
    await _setup(hass, config_entry)
    data = await _dashboard(hass_ws_client, hass, vin=VIN, months=13, charges=5)
    assert {"id": "work", "name": "Arbeit", "icon": None} in data["zones"]
    assert [c["place"] for c in data["charges"]] == ["work", "work", "work", "home", "home"]
    assert not any(c["billing_missing"] for c in data["charges"])
    assert data["not_reimbursed"][0]["evidence"] == ["charging"]
    assert data["not_reimbursed"][0]["tronity_pending"] is False
    assert data["current_month"]["matched_battery_kwh"] == pytest.approx(47.083, abs=0.01)
    assert data["vehicle"]["name"] == "X3"
    assert data["vehicle"]["reconciled"] is True
    assert data["vehicle"]["in_portal"] is True
    assert data["state"] == "deviation"
    # the popup of the status chip jumps to the latest home charge
    assert data["state_item"]["type"] == "charge"
    assert data["state_item"]["id"] in {c["id"] for c in data["charges"]}
    assert data["tariff"] == 0.34
    month = data["current_month"]
    assert month["month"] == "2026-11"
    assert month["refund"] == pytest.approx(20.03, abs=0.01)
    assert month["home_charges"] == 3
    assert month["measured_kwh"] == pytest.approx(58.5, abs=0.01)
    assert month["deviation_kwh"] == pytest.approx(6.418, abs=0.01)
    assert month["not_reimbursed_kwh"] == pytest.approx(6.0, abs=0.01)
    assert month["actual_cost"] == pytest.approx(17.55, abs=0.01)
    assert month["other_vehicles_kwh"] == pytest.approx(4.0)  # the i3, not counted for the X3
    # meter 52.5 kWh vs. 47.08 kWh in the battery (TRONITY/OEM) for the matched charges
    assert month["measured_loss_percent"] == pytest.approx(11.5, abs=0.1)
    assert month["loss_percent"] > 20  # TRONITY's model surcharge
    assert len(data["months"]) == 13
    assert data["months"][-1]["month"] == "2026-11"
    assert data["previous_month"]["refund"] == pytest.approx(4.33, abs=0.01)
    assert len(data["charges"]) == 5
    assert data["charges"][0]["start"] > data["charges"][-1]["start"]
    assert data["not_reimbursed"][0]["kwh"] == pytest.approx(6.0)
    # measured home charges carry no diagnosis; unmeasured ones explain the window and nearby sessions
    assert all(c["diagnosis"] is None for c in data["charges"] if c["status"] in ("ok", "deviation"))
    everything = await _dashboard(hass_ws_client, hass, vin=VIN, months=0, charges=500)
    unmeasured = [c for c in everything["charges"] if c["status"] == "tronity_only"]
    assert unmeasured
    diagnosis = unmeasured[0]["diagnosis"]
    assert diagnosis["window_start"] <= unmeasured[0]["start"]
    assert diagnosis["window_end"] >= unmeasured[0]["end"]
    assert isinstance(diagnosis["sessions"], list)
    assert diagnosis["coverage_gaps"] == []
    assert data["totals"]["refund"] == pytest.approx(24.37, abs=0.01)
    assert data["totals"]["since"] == "2026-10"

    everything = await _dashboard(hass_ws_client, hass, vin=VIN, months=0, charges=5000)
    assert [m["month"] for m in everything["months"]] == ["2026-10", "2026-11"]
    assert len(everything["charges"]) == 19

    # lookup through an entity of the vehicle
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{VIN}_refund_month")
    assert (await _dashboard(hass_ws_client, hass, entity_id=entity_id))["vehicle"]["vin"] == VIN

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/vehicles"})
    vehicles = (await client.receive_json())["result"]
    assert vehicles == [
        {"vin": VIN, "name": "X3", "model": "X3", "in_portal": True, "config_entry_id": config_entry.entry_id}
    ]
    await client.send_json_auto_id({"type": f"{DOMAIN}/dashboard", "vin": "NOPE"})
    assert (await client.receive_json())["error"]["code"] == "not_found"

    # refresh button: reads the portal again and returns fresh dashboard data
    patch_client.get_charges.reset_mock()
    await client.send_json_auto_id({"type": f"{DOMAIN}/refresh", "vin": VIN, "months": 0, "charges": 5000})
    refreshed = await client.receive_json()
    assert refreshed["success"], refreshed
    assert refreshed["result"]["vehicle"]["vin"] == VIN
    assert len(refreshed["result"]["charges"]) == 19
    patch_client.get_charges.assert_awaited()

    http = await hass_client()
    response = await http.get("/tronity_driver/tronity-driver-card.js")
    assert response.status == 200
    assert "tronity-driver-card" in await response.text()


@pytest.mark.parametrize("subentries", BOTH)
async def test_vehicle_leaving_tronity_keeps_data(
    hass: HomeAssistant,
    frozen: Any,
    meter: None,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_ws_client: Any,
) -> None:
    await _setup(hass, config_entry)
    patch_client.get_vehicles.return_value = []
    patch_client.get_charges.return_value = []
    patch_client.get_stats_month.reset_mock()
    await config_entry.runtime_data.coordinator.async_refresh()
    await config_entry.runtime_data.reconciliation.async_refresh()
    await hass.async_block_till_done()

    data = config_entry.runtime_data.coordinator.data
    assert len(data.charges) == 19
    assert data.retired == {next(iter(data.vehicles))}
    patch_client.get_stats_month.assert_not_awaited()
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{VIN}_refund_month")
    assert hass.states.get(entity_id).state == "20.03"

    dashboard = await _dashboard(hass_ws_client, hass, vin=VIN)
    assert dashboard["vehicle"]["in_portal"] is False
    assert dashboard["current_month"]["deviation_kwh"] == pytest.approx(6.418, abs=0.01)

    # survives a restart as well
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(config_entry.runtime_data.coordinator.data.charges) == 19


@pytest.mark.parametrize("subentries", BOTH)
async def test_replacing_charge_point_keeps_history(
    hass: HomeAssistant,
    frozen: Any,
    meter: None,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_ws_client: Any,
) -> None:
    await _setup(hass, config_entry)
    assert hass.config_entries.async_remove_subentry(config_entry, "cp1")
    frozen.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    runtime = config_entry.runtime_data
    log = runtime.store.charge_point_log("cp1")
    assert log["archived_at"]
    assert len(log["sessions"]) == 5
    result = runtime.reconciliation.data
    statuses = sorted(m.status.value for m in result.charges if m.start.month == 11)
    assert statuses == ["deviation", "ok", "ok"]

    dashboard = await _dashboard(hass_ws_client, hass, vin=VIN)
    assert dashboard["current_month"]["measured_kwh"] == pytest.approx(58.5, abs=0.01)
    assert dashboard["state"] == "deviation"


def _ts(iso: str) -> Any:
    from homeassistant.util import dt as dt_util

    return dt_util.parse_datetime(iso)


VEHICLE_SIGNALS = vehicle_subentry(
    charging_entity="binary_sensor.x3_charging", soc_entity="sensor.x3_soc", charge_points=["cp1"]
)


@pytest.fixture
def vehicle_data() -> Any:
    """The X3 reports three charges itself: at home (measured), at work (TRONITY has it), elsewhere."""
    charging = [
        (_ts("2026-11-01T00:00:00+00:00"), False),
        (_ts("2026-11-15T10:00:00+00:00"), True),  # public charger, missing in TRONITY
        (_ts("2026-11-15T12:00:00+00:00"), False),
        (_ts("2026-11-18T06:20:00+00:00"), True),  # at work, TRONITY has it
        (_ts("2026-11-18T17:30:00+00:00"), False),
        (_ts("2026-11-19T18:00:00+00:00"), True),  # at home, measured, TRONITY missing
        (_ts("2026-11-19T21:00:00+00:00"), False),
    ]
    soc = [
        (_ts("2026-11-01T00:00:00+00:00"), 20.0),
        (_ts("2026-11-15T12:10:00+00:00"), 60.0),
        (_ts("2026-11-18T05:00:00+00:00"), 10.0),
        (_ts("2026-11-18T17:40:00+00:00"), 95.0),
        (_ts("2026-11-19T17:00:00+00:00"), 50.0),
        (_ts("2026-11-19T21:10:00+00:00"), 80.0),
    ]

    async def fake_series(hass: Any, *, charging_entity: Any, soc_entity: Any, start: Any, end: Any):
        return (
            [c for c in charging if c[0] >= start or c is charging[0]],
            [s for s in soc if s[0] >= start or s is soc[0]],
            start,
        )

    async def fake_tracker(hass: Any, entity_id: str, when: Any):
        if when.day == 15:
            return "not_home", 48.5, 11.0
        if when.day == 18:
            return "Arbeit", 48.2, 11.57
        return "home", None, None

    with (
        patch("custom_components.tronity_driver.reconciliation.async_vehicle_series", fake_series),
        patch("custom_components.tronity_driver.reconciliation.async_tracker_at", fake_tracker),
    ):
        yield


@pytest.mark.parametrize("subentries", [[charge_point_subentry(), VEHICLE_SIGNALS]])
async def test_vehicle_reported_charges(
    hass: HomeAssistant,
    frozen: Any,
    meter: None,
    vehicle_data: None,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_ws_client: Any,
) -> None:
    hass.states.async_set(
        "zone.work", "0", {"latitude": 48.2, "longitude": 11.57, "radius": 300, "friendly_name": "Arbeit"}
    )
    await _setup(hass, config_entry)
    # the vehicle may use every charge point – also a wallbox added later
    mapping = config_entry.subentries["veh1"]
    assert mapping.data["charge_points"] == []

    data = await _dashboard(hass_ws_client, hass, vin=VIN, months=0, charges=5000)
    assert data["contract_start"] == "2026-10-01"
    assert data["vehicle_detection"]["enabled"] is True
    assert data["vehicle_detection"]["matched"] == 1
    reported = data["vehicle_charges"]
    assert [(r["start"][:10], r["status"], r["place"]) for r in reported] == [("2026-11-15", "missing", None)]
    assert reported[0]["kwh"] == pytest.approx(0.4 * 19.7, abs=0.01)
    assert data["current_month"]["tronity_missing_count"] == 1
    # the measured home session TRONITY missed stays an unreimbursed item at the charge point
    assert data["not_reimbursed"][0]["charge_point"] == "cp1"
    assert data["not_reimbursed"][0]["place"] == "home"
    assert data["not_reimbursed"][0]["power_kw"] == pytest.approx(2.0)
    assert data["charge_points"] == [{"id": "cp1", "title": "Wallbox", "place": "home", "archived": False}]
    home = next(c for c in data["charges"] if c["start"].startswith("2026-11-24T18"))
    assert home["charge_point"] == "cp1"
    assert home["measured_kw"] == pytest.approx(2.0)
    assert home["power_kw"] == pytest.approx(2.0)
    assert home["power_source"] == "meter"
    work = next(c for c in data["charges"] if c["start"].startswith("2026-11-26T09"))
    assert (work["power_kw"], work["power_source"]) == (7.0, "tronity")


@pytest.mark.parametrize("subentries", BOTH)
async def test_contract_start_and_stale_archive(
    hass: HomeAssistant,
    frozen: Any,
    meter: None,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_ws_client: Any,
    hass_storage: dict[str, Any],
) -> None:
    # an older version attributed sessions of another car to the X3 in September
    hass_storage[f"{DOMAIN}.{config_entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}.{config_entry.entry_id}",
        "data": {
            "archive": {
                "months": {VIN: {"2026-09": {"month": "2026-09", "not_reimbursed_kwh": 27.5}}},
                "unreimbursed": {"cp1:old": {"vin": VIN, "start": "2026-09-28T18:00:00+00:00", "kwh": 27.5}},
            }
        },
    }
    await _setup(hass, config_entry)
    data = await _dashboard(hass_ws_client, hass, vin=VIN, months=0, charges=5000)
    assert data["months"][0]["month"] == "2026-10"
    assert sum(m["not_reimbursed_kwh"] or 0 for m in data["months"]) == pytest.approx(6.0)
    stored = archive(config_entry.runtime_data.store)
    assert "2026-09" not in stored["months"][VIN]
    assert "cp1:old" not in stored["unreimbursed"]

    # contract from 20 November on: the session of the 19th and earlier charges are ignored
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, "contract_start": "2026-11-20"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    data = await _dashboard(hass_ws_client, hass, vin=VIN, months=0, charges=5000)
    assert data["contract_start"] == "2026-11-20"
    assert [m["month"] for m in data["months"]] == ["2026-11"]
    assert data["not_reimbursed"] == []
    assert data["current_month"]["not_reimbursed_kwh"] in (None, 0)
    assert min(c["start"] for c in data["charges"]) >= "2026-11-19T23:00"
    assert data["current_month"]["home_charges"] == 3
