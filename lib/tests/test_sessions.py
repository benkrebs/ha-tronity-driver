"""Session detection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tronity_driver.sessions import (
    MeterSession,
    PowerSample,
    Reading,
    SessionSettings,
    clean_series,
    detect_sessions,
)

T0 = datetime(2026, 11, 24, 18, 0, tzinfo=UTC)


def charging(start: datetime, minutes: int, kw: float, base: float, step_s: int = 30) -> list[Reading]:
    """Readings of a meter that reports every ``step_s`` while charging with ``kw``."""
    readings = []
    for second in range(step_s, minutes * 60 + 1, step_s):
        readings.append(Reading(start + timedelta(seconds=second), base + kw * second / 3600))
    return readings


def test_single_shelly_session():
    readings = [Reading(T0 - timedelta(hours=5), 100.0)]
    readings += charging(T0, 120, 2.3, 100.0)
    # standby: tiny increment hours later
    readings.append(Reading(T0 + timedelta(hours=8), 104.61))
    result = detect_sessions(readings, now=T0 + timedelta(hours=10))
    assert len(result.sessions) == 1
    session = result.sessions[0]
    assert session.kwh == pytest.approx(4.6, abs=0.001)
    # the first increment after the idle period is moved to the extrapolated real start
    assert session.start == T0
    assert session.end == T0 + timedelta(minutes=120)
    assert result.open_session is None
    assert result.resume_at == T0 + timedelta(hours=10) - timedelta(minutes=20)
    assert session.profile[0] == (session.start, 0.0)
    assert session.profile[-1][1] == pytest.approx(session.kwh)
    gaps = [b[0] - a[0] for a, b in zip(session.profile, session.profile[1:], strict=False)]
    assert min(gaps[:-1]) >= timedelta(minutes=5)  # last point is the session end


def test_pause_merges_or_splits():
    first = charging(T0, 60, 2.0, 0.0)
    pause_short = charging(T0 + timedelta(minutes=70), 60, 2.0, first[-1].kwh)
    result = detect_sessions([Reading(T0, 0.0), *first, *pause_short], now=T0 + timedelta(hours=5))
    assert len(result.sessions) == 1
    assert result.sessions[0].kwh == pytest.approx(4.0, abs=0.01)

    pause_long = charging(T0 + timedelta(minutes=120), 60, 2.0, first[-1].kwh)
    result = detect_sessions([Reading(T0, 0.0), *first, *pause_long], now=T0 + timedelta(hours=5))
    assert [round(s.kwh, 3) for s in result.sessions] == [2.0, 2.0]


def test_hourly_statistics():
    readings = [Reading(T0 + timedelta(hours=h), v) for h, v in enumerate([10, 10, 12, 14, 15.5, 15.5])]
    result = detect_sessions(readings, now=T0 + timedelta(hours=10))
    assert len(result.sessions) == 1
    session = result.sessions[0]
    assert session.kwh == pytest.approx(5.5)
    assert session.start == T0 + timedelta(hours=1)
    assert session.end == T0 + timedelta(hours=4)


def test_power_based_boundaries():
    power = [
        PowerSample(T0, 0),
        PowerSample(T0 + timedelta(minutes=10), 2300),
        PowerSample(T0 + timedelta(minutes=70), 5),
    ]
    readings = [Reading(T0, 50.0), Reading(T0 + timedelta(minutes=80), 52.3)]
    result = detect_sessions(readings, now=T0 + timedelta(hours=3), power=power)
    assert len(result.sessions) == 1
    session = result.sessions[0]
    assert session.start == T0 + timedelta(minutes=10)
    assert session.end == T0 + timedelta(minutes=70)
    # linear interpolation over the sparse readings: 60/80 of 2.3 kWh
    assert session.kwh == pytest.approx(2.3 * 60 / 80)


def test_power_still_charging_is_open():
    power = [PowerSample(T0, 2300)]
    readings = [Reading(T0, 1.0), Reading(T0 + timedelta(minutes=30), 2.15)]
    result = detect_sessions(readings, now=T0 + timedelta(minutes=30), power=power)
    assert result.sessions == []
    assert result.open_session is not None
    assert result.resume_at == T0


def test_open_session_and_resume():
    readings = [Reading(T0, 0.0), *charging(T0, 30, 2.0, 0.0)]
    result = detect_sessions(readings, now=T0 + timedelta(minutes=35))
    assert result.sessions == []
    assert result.open_session is not None
    assert result.open_session.kwh == pytest.approx(1.0, abs=0.01)
    assert result.resume_at == result.open_session.start


def test_standby_does_not_extend_sessions():
    readings = [Reading(T0, 0.0), *charging(T0, 60, 2.0, 0.0)]
    # standby: 1 Wh every 10 minutes for hours (dense but far below the minimum power)
    base = readings[-1].kwh
    readings += [Reading(T0 + timedelta(minutes=60 + 10 * i), base + 0.001 * i) for i in range(1, 30)]
    readings += charging(T0 + timedelta(hours=7), 60, 2.0, readings[-1].kwh)
    result = detect_sessions(readings, now=T0 + timedelta(hours=10))
    assert [round(s.kwh, 2) for s in result.sessions] == [2.0, 2.0]
    assert result.sessions[0].end == T0 + timedelta(minutes=60)


def test_min_energy_filter():
    readings = [Reading(T0, 0.0), *charging(T0, 5, 2.0, 0.0)]
    settings = SessionSettings(min_energy_kwh=0.5)
    assert detect_sessions(readings, now=T0 + timedelta(hours=2), settings=settings).sessions == []


def test_clean_series_reset_and_glitch():
    glitch = clean_series(
        [
            Reading(T0, 100),
            Reading(T0 + timedelta(1), 100.5),
            Reading(T0 + timedelta(2), 0),
            Reading(T0 + timedelta(3), 101),
        ]
    )
    assert [r.kwh for r in glitch] == [0, 0.5, 0.5, 1.0]
    reset = clean_series([Reading(T0, 100), Reading(T0 + timedelta(1), 2), Reading(T0 + timedelta(2), 3)])
    assert [r.kwh for r in reset] == [0, 0, 3]  # 2 kWh after the reset + 1 kWh
    duplicate = clean_series([Reading(T0, 1), Reading(T0, 2)])
    assert [r.kwh for r in duplicate] == [1]


def test_energy_between_and_roundtrip():
    session = MeterSession(
        start=T0,
        end=T0 + timedelta(hours=2),
        kwh=4.0,
        profile=((T0, 0.0), (T0 + timedelta(hours=1), 3.0), (T0 + timedelta(hours=2), 4.0)),
    )
    assert session.energy_at(T0 - timedelta(hours=1)) == 0
    assert session.energy_at(T0 + timedelta(minutes=30)) == pytest.approx(1.5)
    middle = session.energy_between(T0 + timedelta(minutes=30), T0 + timedelta(minutes=90))
    assert middle == pytest.approx(2.0)
    assert session.energy_between(T0, T0) == 0
    assert session.energy_at(T0 + timedelta(hours=3)) == 4.0
    assert MeterSession.from_dict(session.as_dict()) == session
    assert session.id == T0.isoformat()
    assert session.duration == timedelta(hours=2)
