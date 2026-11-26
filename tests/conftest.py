"""Fixtures for the Home Assistant integration tests."""

from __future__ import annotations

import json
from collections.abc import Generator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tronity_driver.api import Card, Charge, Driver, MonthStats, User, Vehicle, YearStats
from custom_components.tronity_driver.api.reconcile import CandidateSignals
from custom_components.tronity_driver.api.sessions import Reading
from custom_components.tronity_driver.const import (
    CONF_API_URL,
    CONF_CHARGE_POINTS,
    CONF_CHARGING_ENTITY,
    CONF_DEVICE_ID,
    CONF_ENERGY_ENTITY,
    CONF_INITIAL_SID,
    CONF_LOCATION_ENTITY,
    CONF_PORTAL_URL,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_SOC_ENTITY,
    CONF_VEHICLE_ID,
    CONF_VIN,
    CONF_ZONE,
    DEFAULT_OPTIONS,
    DOMAIN,
    SUBENTRY_CHARGE_POINT,
    SUBENTRY_VEHICLE,
)

FIXTURES = Path(__file__).parents[1] / "lib" / "tests" / "fixtures"
NOW = "2026-11-26T12:00:00+00:00"
USER_ID = "000000000000000000000001"
VEHICLE_ID = "00000000-0000-4000-8000-000000000001"
VIN = "WBA00000000000001"
ENERGY_ENTITY = "sensor.wallbox_energy"


def load(name: str) -> Any:
    """Load a library fixture."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
async def _recorder_first(recorder_mock: Any) -> None:
    """The integration depends on the recorder; it must be set up before hass."""


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components in every test."""


@pytest.fixture(autouse=True)
async def berlin(hass: HomeAssistant) -> None:
    """Use the time zone the portal statistics are computed in."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"


@pytest.fixture
def frozen(freezer: Any) -> Any:
    """Freeze time at a moment covered by the fixtures."""
    freezer.move_to(NOW)
    return freezer


@pytest.fixture
def fake_client() -> MagicMock:
    """Client returning the anonymised portal data."""
    client = MagicMock()
    client.auth.portal_url = "https://lim.tronity.io"
    client.auth.sid = "SID"
    client.get_user = AsyncMock(return_value=User.from_api(load("users_me.json")))
    client.get_driver = AsyncMock(return_value=Driver.from_api(load("drivers.json")))
    client.get_vehicles = AsyncMock(return_value=[Vehicle.from_api(v) for v in load("vehicles.json")["data"]])
    client.get_cards = AsyncMock(return_value=[Card.from_api(c) for c in load("cards.json")])
    client.get_charges = AsyncMock(return_value=[Charge.from_api(c) for c in load("charges.json")["data"]])
    client.get_stats_month = AsyncMock(
        return_value=[MonthStats.from_api(m) for m in load("stats_month.json")]
    )
    client.get_stats_year = AsyncMock(return_value=[YearStats.from_api(y) for y in load("stats_year.json")])
    client.trigger_sync = AsyncMock(return_value=True)
    client.close = AsyncMock()
    client.logout = AsyncMock()
    return client


@pytest.fixture
def patch_client(fake_client: MagicMock) -> Generator[MagicMock]:
    """Use the fake client in the integration."""
    with patch("custom_components.tronity_driver.TronityClient", return_value=fake_client):
        yield fake_client


def charge_point_subentry(**data: Any) -> ConfigSubentryData:
    """Charge point subentry data."""
    return ConfigSubentryData(
        data={
            CONF_ENERGY_ENTITY: ENERGY_ENTITY,
            CONF_POWER_ENTITY: None,
            CONF_ZONE: "zone.home",
            CONF_PRICE_ENTITY: None,
            CONF_PRICE_FIXED: 0.30,
            **data,
        },
        subentry_id="cp1",
        subentry_type=SUBENTRY_CHARGE_POINT,
        title="Wallbox",
        unique_id=ENERGY_ENTITY,
    )


def vehicle_subentry(**data: Any) -> ConfigSubentryData:
    """Vehicle mapping subentry data."""
    return ConfigSubentryData(
        data={
            CONF_VEHICLE_ID: VEHICLE_ID,
            CONF_VIN: VIN,
            CONF_DEVICE_ID: None,
            CONF_SOC_ENTITY: None,
            CONF_LOCATION_ENTITY: "device_tracker.x3",
            CONF_CHARGING_ENTITY: None,
            CONF_CHARGE_POINTS: [],
            **data,
        },
        subentry_id="veh1",
        subentry_type=SUBENTRY_VEHICLE,
        title=f"X3 ({VIN})",
        unique_id=VIN,
    )


@pytest.fixture
def subentries() -> list[ConfigSubentryData]:
    """Subentries of the config entry (none by default)."""
    return []


@pytest.fixture
def config_entry(hass: HomeAssistant, subentries: list[ConfigSubentryData]) -> MockConfigEntry:
    """A configured TRONITY account."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="driver@example.com",
        unique_id=USER_ID,
        data={
            CONF_EMAIL: "driver@example.com",
            CONF_PASSWORD: "pw",
            CONF_PORTAL_URL: "https://lim.tronity.io",
            CONF_API_URL: None,
            CONF_INITIAL_SID: "SID",
        },
        options=dict(DEFAULT_OPTIONS),
        subentries_data=subentries,
    )
    entry.add_to_hass(hass)
    return entry


# measured sessions: (start, hours, kWh) – UTC
SESSIONS = [
    ("2026-11-19T18:00:00+00:00", 3.0, 6.0),  # X3 charging per HA, no TRONITY charge → not reimbursed
    ("2026-11-20T16:00:00+00:00", 2.0, 4.0),  # another car (i3) at the same charge point
    ("2026-11-21T13:30:00+00:00", 9.75, 19.5),  # TRONITY 21.229 → +8.9 % ok
    ("2026-11-23T17:20:00+00:00", 6.5, 13.0),  # TRONITY 14.2 → +9.2 % ok
    ("2026-11-24T18:20:00+00:00", 10.0, 20.0),  # TRONITY 23.489 → +17.4 % deviation
]


def meter_readings() -> list[Reading]:
    """Cumulative meter readings every 5 minutes while charging."""
    readings = [Reading(dt_util.parse_datetime("2026-09-01T00:00:00+00:00"), 1000.0)]
    total = 1000.0
    for start_iso, hours, kwh in SESSIONS:
        start = dt_util.parse_datetime(start_iso)
        assert start is not None
        steps = int(hours * 12)
        for step in range(1, steps + 1):
            readings.append(Reading(start + timedelta(minutes=5 * step), total + kwh * step / steps))
        total += kwh
    return readings


@pytest.fixture
def meter():
    """Patch the recorder access of the reconciliation."""
    readings = meter_readings()

    async def fake_readings(hass: Any, entity_id: str, start: datetime, end: datetime):
        before = [r for r in readings if r.ts <= start]
        inside = [r for r in readings if start < r.ts <= end]
        initial = [Reading(start, before[-1].kwh)] if before else []
        return initial + inside, "state"

    async def fake_signals(hass: Any, **kwargs: Any) -> CandidateSignals:
        # the X3 reports "charging" only for its own session TRONITY missed
        if kwargs["start"].day == 19:
            return CandidateSignals(zone=1.0, charging=1.0)
        return CandidateSignals(zone=1.0)

    with (
        patch("custom_components.tronity_driver.reconciliation.async_meter_readings", fake_readings),
        patch("custom_components.tronity_driver.reconciliation.async_candidate_signals", fake_signals),
    ):
        yield
