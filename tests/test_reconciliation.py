"""Reconciliation of measured home charging against TRONITY."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.statistics import list_statistic_ids
from homeassistant.components.recorder.util import get_instance
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.tronity_driver.const import DOMAIN

from .conftest import ENERGY_ENTITY, VIN, charge_point_subentry, vehicle_subentry


@pytest.mark.parametrize("subentries", [[charge_point_subentry(), vehicle_subentry()]])
async def test_reconciliation(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen,
    meter,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    hass.states.async_set(ENERGY_ENTITY, "1058.5", {"unit_of_measurement": "kWh"})
    events: list[Any] = []
    hass.bus.async_listen(f"{DOMAIN}_event", events.append)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    registry = er.async_get(hass)

    def state(domain: str, unique_id: str) -> Any:
        entity_id = registry.async_get_entity_id(domain, DOMAIN, unique_id)
        assert entity_id, unique_id
        return hass.states.get(entity_id)

    def value(key: str, domain: str = "sensor") -> str:
        return state(domain, f"{VIN}_{key}").state

    assert value("home_charging_state") == "deviation"
    assert float(value("last_deviation_percent")) == pytest.approx(17.45, abs=0.01)
    assert float(value("last_deviation_energy")) == pytest.approx(3.489, abs=0.001)
    assert float(value("last_deviation_cost")) == pytest.approx(1.19, abs=0.01)
    assert float(value("deviation_month_energy")) == pytest.approx(6.418, abs=0.01)
    assert float(value("measured_home_energy_month")) == pytest.approx(58.5, abs=0.01)
    assert value("measured_sessions_month") == "4"
    assert value("not_reimbursed_month_count") == "1"
    assert float(value("not_reimbursed_month_energy")) == pytest.approx(6.0, abs=0.01)
    assert float(value("not_reimbursed_month_cost")) == pytest.approx(2.04, abs=0.01)
    assert float(value("actual_cost_month")) == pytest.approx(17.55, abs=0.01)
    assert float(value("refund_balance_month")) == pytest.approx(20.03 - 17.55, abs=0.01)
    assert value("reconciliation_problem", "binary_sensor") == "on"
    problems = state("binary_sensor", f"{VIN}_reconciliation_problem").attributes["items"]
    assert {p["type"] for p in problems} == {"deviation", "not_reimbursed"}
    assert value("home_charging", "binary_sensor") == "off"

    cp = "cp_cp1"
    assert state("sensor", f"{cp}_sessions_month").state == "5"
    assert float(state("sensor", f"{cp}_energy_month").state) == pytest.approx(62.5, abs=0.01)
    assert float(state("sensor", f"{cp}_last_session_energy").state) == pytest.approx(20.0, abs=0.01)
    assert state("sensor", f"{cp}_last_session_vehicle").state == "X3"
    assert float(state("sensor", f"{cp}_unassigned_energy_month").state) == pytest.approx(4.0)  # the i3
    assert state("binary_sensor", f"{cp}_charging").state == "off"

    fired = sorted(e.data["type"] for e in events)
    assert fired == ["deviation", "not_reimbursed"]

    await async_wait_recording_done(hass)
    stats = await get_instance(hass).async_add_executor_job(list_statistic_ids, hass)
    ids = {s["statistic_id"] for s in stats}
    vin = VIN.lower()
    for key in ("energy", "home_energy", "refund", "measured_home_energy", "deviation_percent"):
        assert f"{DOMAIN}:{vin}_{key}" in ids

    # the session log survives a reload without re-reading the recorder
    runtime = config_entry.runtime_data
    log = runtime.store.charge_point_log("cp1")
    assert len(log["sessions"]) == 5
    assert not ir.async_get(hass).async_get_issue(DOMAIN, "meter_unavailable_cp1")

    # calendar contains the unreimbursed session
    calendar = hass.states.get("calendar.x3_ladungen")
    assert calendar is not None


@pytest.mark.parametrize("subentries", [[charge_point_subentry(), vehicle_subentry()]])
async def test_meter_missing_creates_issue(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    with patch(
        "custom_components.tronity_driver.reconciliation.async_meter_readings",
        return_value=([], "state"),
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "meter_unavailable_cp1")
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{VIN}_home_charging_state")
    # without any meter data the home charges cannot be judged
    assert hass.states.get(entity_id).state == "no_data"
