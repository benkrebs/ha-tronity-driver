"""Dashboard websocket API, card and long-term data retention."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.tronity_driver.const import DOMAIN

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
