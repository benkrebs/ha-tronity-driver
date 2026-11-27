"""Config, options and subentry flows."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.const import CONF_EMAIL, CONF_NAME, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tronity_driver.api import (
    TronityAuthError,
    TronityConnectionError,
    TronityLoginFlowError,
    TronityMfaRequiredError,
    User,
)
from custom_components.tronity_driver.const import (
    CONF_CHARGE_POINTS,
    CONF_CHARGING_ENTITY,
    CONF_DEVIATION_PERCENT,
    CONF_DEVICE_ID,
    CONF_ENERGY_ENTITY,
    CONF_INITIAL_SID,
    CONF_LOCATION_ENTITY,
    CONF_PORTAL_URL,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_SCAN_INTERVAL,
    CONF_SOC_ENTITY,
    CONF_VEHICLE_ID,
    CONF_VIN,
    DOMAIN,
    SUBENTRY_CHARGE_POINT,
    SUBENTRY_VEHICLE,
)

from .conftest import ENERGY_ENTITY, USER_ID, VEHICLE_ID, VIN, charge_point_subentry, load

USER = User.from_api(load("users_me.json"))
INPUT = {
    CONF_EMAIL: " driver@example.com ",
    CONF_PASSWORD: "pw",
    CONF_PORTAL_URL: "lim.tronity.io",
    "advanced": {},
}


@pytest.fixture
def validate():
    """Mock the portal login of the flow."""
    with patch(
        "custom_components.tronity_driver.config_flow._validate",
        AsyncMock(return_value=(USER, "SID-NEW")),
    ) as mock:
        yield mock


async def test_user_flow(hass: HomeAssistant, validate: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.tronity_driver.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "driver@example.com"
    assert result["data"][CONF_PORTAL_URL] == "https://lim.tronity.io"
    assert result["data"][CONF_INITIAL_SID] == "SID-NEW"
    assert result["options"][CONF_SCAN_INTERVAL] == 30
    assert result["result"].unique_id == USER_ID
    validate.assert_awaited_once_with(hass, "driver@example.com", "pw", "https://lim.tronity.io", None)


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (TronityAuthError("x"), "invalid_auth"),
        (TronityMfaRequiredError("x"), "mfa_required"),
        (TronityLoginFlowError("x"), "login_flow_changed"),
        (TronityConnectionError("x"), "cannot_connect"),
        (RuntimeError("x"), "unknown"),
    ],
)
async def test_user_flow_errors(hass: HomeAssistant, error: Exception, key: str) -> None:
    with patch("custom_components.tronity_driver.config_flow._validate", AsyncMock(side_effect=error)):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}


async def test_user_flow_invalid_url(hass: HomeAssistant, validate: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**INPUT, CONF_PORTAL_URL: "https://"}
    )
    assert result["errors"] == {CONF_PORTAL_URL: "invalid_url"}


async def test_already_configured(
    hass: HomeAssistant, validate: AsyncMock, config_entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, validate: AsyncMock, config_entry: MockConfigEntry) -> None:
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    with patch("custom_components.tronity_driver.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new"})
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "new"
    assert config_entry.data[CONF_INITIAL_SID] == "SID-NEW"


async def test_reauth_wrong_account(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    other = User.from_api({**load("users_me.json"), "id": "someone-else"})
    with patch(
        "custom_components.tronity_driver.config_flow._validate",
        AsyncMock(return_value=(other, "S")),
    ):
        result = await config_entry.start_reauth_flow(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new"})
    assert result["reason"] == "wrong_account"


async def test_reconfigure(hass: HomeAssistant, validate: AsyncMock, config_entry: MockConfigEntry) -> None:
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    with patch("custom_components.tronity_driver.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_PASSWORD: "pw2",
                CONF_PORTAL_URL: "https://lim.tronity.io/",
                "advanced": {"api_url": "https://api-lim.tronity.io/"},
            },
        )
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data["api_url"] == "https://api-lim.tronity.io"
    assert config_entry.data[CONF_PASSWORD] == "pw2"


async def test_options_flow(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    sections = {str(key): value for key, value in result["data_schema"].schema.items()}
    assert set(sections) == {"polling", "reconciliation", "detection"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "polling": {"scan_interval": 15, "trigger_sync": False, "sync_interval": 120},
            "reconciliation": {
                "deviation_percent": 7,
                "deviation_kwh": 1.0,
                "tolerance": 15,
                "tronity_wait": 24,
            },
            "detection": {
                "min_power": 500,
                "max_gap": 30,
                "min_session_kwh": 1.0,
                "backfill_days": 90,
            },
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_DEVIATION_PERCENT] == 7
    assert config_entry.options["trigger_sync"] is False
    assert "contract_start" not in config_entry.options  # default: first TRONITY charge

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "polling": {"scan_interval": 15, "trigger_sync": False, "sync_interval": 120},
            "reconciliation": {
                "contract_start": "2026-10-15",
                "deviation_percent": 7,
                "deviation_kwh": 1.0,
                "tolerance": 15,
                "tronity_wait": 24,
            },
            "detection": {"min_power": 500, "max_gap": 30, "min_session_kwh": 1.0, "backfill_days": 90},
        },
    )
    assert config_entry.options["contract_start"] == "2026-10-15"


async def test_charge_point_subentry(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    hass.states.async_set(ENERGY_ENTITY, "100.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.plug_power", "5", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.wrong", "1", {"unit_of_measurement": "W"})

    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_CHARGE_POINT), context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    base = {CONF_NAME: "Shelly", CONF_ENERGY_ENTITY: ENERGY_ENTITY, "zone": "zone.home"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {**base, CONF_ENERGY_ENTITY: "sensor.wrong"}
    )
    assert result["errors"] == {CONF_ENERGY_ENTITY: "invalid_energy_unit"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {**base, CONF_PRICE_ENTITY: "sensor.price", CONF_PRICE_FIXED: 0.3},
    )
    assert result["errors"] == {"base": "price_conflict"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {**base, "power_entity": "sensor.plug_power", CONF_PRICE_FIXED: 0.31}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    subentry = next(iter(config_entry.subentries.values()))
    assert subentry.title == "Shelly"
    assert subentry.unique_id == ENERGY_ENTITY
    assert subentry.data[CONF_PRICE_FIXED] == 0.31
    assert subentry.data["power_entity"] == "sensor.plug_power"

    # same meter twice is rejected
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_CHARGE_POINT), context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], base)
    assert result["errors"] == {CONF_ENERGY_ENTITY: "already_configured"}

    # reconfigure
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_CHARGE_POINT),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": subentry.subentry_id},
    )
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {**base, CONF_NAME: "Wallbox"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.subentries[subentry.subentry_id].title == "Wallbox"
    assert config_entry.subentries[subentry.subentry_id].data[CONF_PRICE_FIXED] is None


@pytest.mark.parametrize("subentries", [[charge_point_subentry()]])
async def test_vehicle_subentry(
    hass: HomeAssistant,
    frozen,
    patch_client: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    hass.states.async_set(ENERGY_ENTITY, "100.0", {"unit_of_measurement": "kWh"})
    # a vehicle device of another integration carrying the VIN
    other = MockConfigEntry(domain="bmw_connected_drive")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("bmw_connected_drive", VIN)}, name="iX3"
    )
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        "bmw",
        "soc",
        device_id=device.id,
        original_device_class="battery",
        suggested_object_id="x3_battery",
    )
    registry.async_get_or_create(
        "device_tracker", "bmw", "loc", device_id=device.id, suggested_object_id="x3"
    )
    registry.async_get_or_create(
        "binary_sensor",
        "bmw",
        "chg",
        device_id=device.id,
        original_device_class="battery_charging",
        suggested_object_id="x3_charging",
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_VEHICLE), context={"source": SOURCE_USER}
    )
    assert result["step_id"] == "user"
    schema = result["data_schema"].schema
    device_key = next(k for k in schema if str(k) == CONF_DEVICE_ID)
    assert device_key.description["suggested_value"] == device.id

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_VEHICLE_ID: VEHICLE_ID, CONF_DEVICE_ID: device.id}
    )
    assert result["step_id"] == "signals"
    suggested = {
        str(k): k.description["suggested_value"] for k in result["data_schema"].schema if k.description
    }
    assert suggested[CONF_SOC_ENTITY] == "sensor.x3_battery"
    assert suggested[CONF_LOCATION_ENTITY] == "device_tracker.x3"
    assert suggested[CONF_CHARGING_ENTITY] == "binary_sensor.x3_charging"
    assert CONF_CHARGE_POINTS not in suggested  # empty = every charge point, also future ones

    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {**suggested})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    mapping = next(s for s in config_entry.subentries.values() if s.subentry_type == SUBENTRY_VEHICLE)
    assert mapping.unique_id == VIN
    assert mapping.data[CONF_VIN] == VIN
    assert mapping.data[CONF_DEVICE_ID] == device.id
    assert mapping.data[CONF_CHARGE_POINTS] == []

    # all vehicles mapped now
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_VEHICLE), context={"source": SOURCE_USER}
    )
    assert result["reason"] == "no_vehicles"

    # reconfigure
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_VEHICLE),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": mapping.subentry_id},
    )
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_LOCATION_ENTITY: "device_tracker.x3"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.subentries[mapping.subentry_id].data[CONF_SOC_ENTITY] is None


async def test_vehicle_subentry_needs_loaded_entry(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_VEHICLE), context={"source": SOURCE_USER}
    )
    assert result["reason"] == "entry_not_loaded"


async def test_reauth_loaded_entry_uses_listener(
    hass: HomeAssistant, frozen, validate: AsyncMock, patch_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new"})
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "new"
    assert config_entry.state.value == "loaded"
