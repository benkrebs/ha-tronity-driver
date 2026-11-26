"""Setup and portal entities."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from homeassistant.components.recorder import Recorder
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.tronity_driver import async_remove_config_entry_device
from custom_components.tronity_driver.api import (
    Charge,
    TronityAuthError,
    TronityConnectionError,
    TronityLoginFlowError,
)
from custom_components.tronity_driver.const import DOMAIN

from .conftest import VIN


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_sensors(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, VIN), config_entry.entry_id)
    assert device is not None
    assert device.name == "X3"
    assert device.manufacturer == "BMW"
    assert device.serial_number == VIN

    def state(key: str) -> str:
        entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{VIN}_{key}") or er.async_get(
            hass
        ).async_get_entity_id("binary_sensor", DOMAIN, f"{VIN}_{key}")
        assert entity_id, key
        current = hass.states.get(entity_id)
        assert current is not None, key
        return current.state

    assert state("last_charge_energy") == "17.049"
    assert state("last_charge_category") == "unassigned"
    assert state("last_home_charge_energy") == "23.489"
    assert state("home_charges_month") == "3"
    assert state("charges_month") == "11"
    assert state("home_energy_month") == "58.918"
    assert state("refund_month") == "20.03"
    assert state("refund_previous_month") == "4.33"
    assert state("refund_year") == "24.37"
    assert state("home_tariff") == "0.34"
    assert state("odometer") != "unknown"
    assert float(state("loss_factor_month")) > 15
    assert state("sync_stale") == "off"

    patch_client.trigger_sync.assert_awaited_once()
    assert hass.states.get("calendar.x3_ladungen") is not None
    assert hass.states.get("event.x3_lade_ereignisse") is not None

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_calendar_events(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
    hass_client,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client()
    response = await client.get(
        "/api/calendars/calendar.x3_ladungen?start=2026-11-20T00:00:00Z&end=2026-11-27T00:00:00Z"
    )
    events = await response.json()
    assert len(events) == 7
    home = [e for e in events if e["summary"].startswith("Heimladung")]
    assert len(home) == 3
    assert "7.99 EUR" in home[-1]["summary"]
    assert "VIN" in home[-1]["description"]


async def test_new_charge_event(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    events = []
    hass.bus.async_listen(f"{DOMAIN}_event", events.append)
    existing = patch_client.get_charges.return_value
    new = existing[-1].raw | {
        "id": "new-home",
        "cardId": existing[1].card_id,
        "startTime": 1795_690_000_000,
        "endTime": 1795_700_000_000,
    }

    patch_client.get_charges.return_value = [*existing, Charge.from_api(new)]
    frozen.tick(timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    types = sorted(e.data["type"] for e in events)
    assert types == ["new_charge", "new_home_charge"]
    assert events[0].data["vin"] == VIN
    state = hass.states.get("event.x3_lade_ereignisse")
    assert state.attributes["event_type"] == "new_home_charge"


async def test_auth_failure_starts_reauth(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    patch_client.get_user.side_effect = TronityAuthError("nope")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_connection_error_retries(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    patch_client.get_user.side_effect = TronityConnectionError("down")
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_login_flow_issue(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    patch_client.get_user.side_effect = TronityLoginFlowError("changed")
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"login_flow_changed_{config_entry.entry_id}")


async def test_remove_device(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    frozen,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)

    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, VIN), config_entry.entry_id)
    assert not await async_remove_config_entry_device(hass, config_entry, device)
    stale = dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id, identifiers={(DOMAIN, "cp_gone")}
    )
    assert await async_remove_config_entry_device(hass, config_entry, stale)
