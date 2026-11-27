"""Actions and diagnostics."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.tronity_driver.const import DOMAIN

from .conftest import ENERGY_ENTITY, VIN, charge_point_subentry, vehicle_subentry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.states.async_set(ENERGY_ENTITY, "1058.5", {"unit_of_measurement": "kWh"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_get_charges(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen: Any,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    response = await hass.services.async_call(
        DOMAIN,
        "get_charges",
        {"start": "2026-11-01T00:00:00+01:00", "category": "home", "vin": VIN},
        blocking=True,
        return_response=True,
    )
    assert response["count"] == 3
    assert response["cost"] == pytest.approx(20.03, abs=0.01)
    assert {c["vin"] for c in response["charges"]} == {VIN}
    assert response["charges"][0]["rate"] == "Laden Zuhause 2026"

    everything = await hass.services.async_call(
        DOMAIN,
        "get_charges",
        {"config_entry_id": config_entry.entry_id},
        blocking=True,
        return_response=True,
    )
    assert everything["count"] == 19

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "get_charges", {"config_entry_id": "nope"}, blocking=True, return_response=True
        )


async def test_refresh(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen: Any,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    calls = patch_client.get_charges.await_count
    await hass.services.async_call(DOMAIN, "refresh", {}, blocking=True)
    assert patch_client.get_charges.await_count == calls + 1


@pytest.mark.parametrize("subentries", [[charge_point_subentry(), vehicle_subentry()]])
async def test_get_reconciliation_and_diagnostics(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen: Any,
    meter: None,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_client: Any,
) -> None:
    await _setup(hass, config_entry)
    response = await hass.services.async_call(
        DOMAIN,
        "get_reconciliation",
        {"start": "2026-11-01T00:00:00+01:00"},
        blocking=True,
        return_response=True,
    )
    statuses = sorted(c["status"] for c in response["charges"])
    assert statuses == ["deviation", "ok", "ok"]
    assert response["not_reimbursed"][0]["kwh"] == pytest.approx(6.0)
    assert response["not_reimbursed"][0]["vin"] == VIN
    assert response["vehicle_charges"] == []  # no charging status/SoC mapped
    assert len(response["sessions"]) == 5
    assert list(response["months"][VIN]) == ["2026-11"]

    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    text = json.dumps(diagnostics)
    assert "driver@example.com" not in text
    assert '"pw"' not in text
    assert "Musterstraße" not in text
    assert diagnostics["reconciliation"]["sessions"] == 5
    assert diagnostics["portal"]["charges_count"] == 19
