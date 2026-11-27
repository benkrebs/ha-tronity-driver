"""Charges detected from the vehicle's own data."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tronity_driver.vehicle import VehicleCharge, VehicleChargeSettings, detect_vehicle_charges

T0 = datetime(2026, 11, 24, 17, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


def test_charging_status_with_soc():
    charging = [
        (at(-1), False),
        (at(0), True),
        (at(4), None),  # unavailable for a moment – merged
        (at(4.2), True),
        (at(8), False),
        (at(20), True),  # preconditioning: "charging" without rising SoC
        (at(20.5), False),
        (NOW - timedelta(minutes=10), True),  # still charging
    ]
    soc = [(at(-2), 20.0), (at(3), 50.0), (at(8.3), 90.0), (at(20.2), 90.0)]
    result = detect_vehicle_charges(charging=charging, soc=soc, now=NOW, battery_kwh=20.0)
    assert len(result.charges) == 1
    charge = result.charges[0]
    assert (charge.start, charge.end) == (at(0), at(8))
    assert (charge.soc_start, charge.soc_end) == (20.0, 90.0)
    assert charge.kwh == pytest.approx(14.0)
    assert charge.source == "charging"
    assert result.resume_at == NOW - timedelta(minutes=45)  # final only after the SoC settled


def test_soc_only():
    soc = [
        (at(0), 30.0),
        (at(1), 40.0),
        (at(2), 55.0),
        (at(5), 55.0),
        (at(6), 50.0),  # driving
        (at(10), 51.0),  # noise below the minimum rise
        (at(30), 51.0),
        (at(31), 80.0),  # second charge
    ]
    result = detect_vehicle_charges(soc=soc, now=NOW, battery_kwh=None)
    assert [(c.start, c.end, c.soc_delta) for c in result.charges] == [
        (at(0), at(2), 25.0),
        (at(30), at(31), 29.0),
    ]
    assert all(c.kwh is None and c.source == "soc" for c in result.charges)
    # a rise that may still continue stays open
    late = detect_vehicle_charges(soc=[(NOW - timedelta(hours=2), 10.0), (NOW, 30.0)], now=NOW)
    assert late.charges == []
    assert late.resume_at == NOW - timedelta(hours=6)


def test_short_and_roundtrip():
    charging = [(at(0), True), (at(0.02), False)]
    assert detect_vehicle_charges(charging=charging, now=NOW).charges == []
    settings = VehicleChargeSettings(min_duration=timedelta(0))
    charge = detect_vehicle_charges(charging=charging, now=NOW, settings=settings).charges[0]
    placed = charge.with_place("home", 48.1, 11.6)
    assert VehicleCharge.from_dict(placed.as_dict()) == placed
    assert placed.id == at(0).isoformat()
    assert placed.soc_delta is None
