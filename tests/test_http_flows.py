"""Flows through the HTTP API (exercises schema serialisation like the frontend)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import ENERGY_ENTITY, charge_point_subentry


@pytest.mark.parametrize("subentries", [[charge_point_subentry()]])
async def test_subentry_flows_over_http(
    hass: HomeAssistant,
    frozen: Any,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_client: Any,
) -> None:
    hass.states.async_set(ENERGY_ENTITY, "1.0", {"unit_of_measurement": "kWh"})
    assert await async_setup_component(hass, "config", {})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client()

    for subentry_type in ("vehicle", "charge_point"):
        response = await client.post(
            "/api/config/config_entries/subentries/flow",
            json={"handler": [config_entry.entry_id, subentry_type], "show_advanced_options": False},
        )
        body = await response.text()
        assert response.status == 200, body

    response = await client.post(
        "/api/config/config_entries/options/flow", json={"handler": config_entry.entry_id}
    )
    assert response.status == 200, await response.text()
    response = await client.post(
        "/api/config/config_entries/flow", json={"handler": "tronity_driver", "show_advanced_options": True}
    )
    assert response.status == 200, await response.text()
