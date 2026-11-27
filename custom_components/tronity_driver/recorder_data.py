"""Read meter readings and vehicle signals from the recorder."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from homeassistant.components.recorder import history
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.components.recorder.util import get_instance
from homeassistant.const import (
    ATTR_FRIENDLY_NAME,
    ATTR_GPS_ACCURACY,
    ATTR_LATITUDE,
    ATTR_LONGITUDE,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_HOME,
    UnitOfEnergy,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util
from homeassistant.util import location as location_util

from .api.reconcile import CandidateSignals
from .api.sessions import PowerSample, Reading
from .const import CHARGING_STATES

ENERGY_FACTORS = {
    UnitOfEnergy.WATT_HOUR: 0.001,
    UnitOfEnergy.KILO_WATT_HOUR: 1.0,
    UnitOfEnergy.MEGA_WATT_HOUR: 1000.0,
}
ATTR_RADIUS = "radius"
POWER_FACTORS = {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}

type StateSeries = list[tuple[datetime, str]]


def _float(value: str) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def energy_factor(hass: HomeAssistant, entity_id: str) -> float | None:
    """Factor to convert the entity's state to kWh (``None`` if not an energy unit)."""
    state = hass.states.get(entity_id)
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
    return ENERGY_FACTORS.get(unit) if unit else None


def _states_start(hass: HomeAssistant, start: datetime) -> datetime:
    """Earliest time for which raw states are still kept."""
    keep_days = get_instance(hass).keep_days
    return max(start, dt_util.utcnow() - timedelta(days=keep_days) + timedelta(hours=1))


async def async_state_series(
    hass: HomeAssistant, entity_id: str, start: datetime, end: datetime
) -> StateSeries:
    """State changes ``(time, state)`` incl. the state at ``start``."""

    def _fetch() -> list[State]:
        return history.state_changes_during_period(
            hass, start, end, entity_id, no_attributes=True, include_start_time_state=True
        ).get(entity_id.lower(), [])

    states = await get_instance(hass).async_add_executor_job(_fetch)
    return [(max(s.last_changed, start), s.state) for s in states]


async def async_meter_readings(
    hass: HomeAssistant, entity_id: str, start: datetime, end: datetime
) -> tuple[list[Reading], str]:
    """Cumulative kWh readings; hourly statistics where raw states are already purged.

    Returns the readings and the quality (``state`` or ``hour``).
    """
    readings: list[Reading] = []
    quality = "state"
    states_start = _states_start(hass, start)
    if start < states_start:
        quality = "hour"

        def _stats() -> list[Reading]:
            rows = statistics_during_period(
                hass, start, states_start, {entity_id}, "hour", {"energy": "kWh"}, {"state"}
            ).get(entity_id, [])
            result = []
            for row in rows:
                value = row.get("state")
                if value is not None:
                    ts = dt_util.utc_from_timestamp(row["start"]) + timedelta(hours=1)
                    result.append(Reading(ts, float(value)))
            return result

        readings.extend(await get_instance(hass).async_add_executor_job(_stats))
    factor = energy_factor(hass, entity_id) or 1.0
    for ts, raw in await async_state_series(hass, entity_id, states_start, end):
        if (value := _float(raw)) is not None:
            readings.append(Reading(ts, value * factor))
    return readings, quality


async def async_power_samples(
    hass: HomeAssistant, entity_id: str, start: datetime, end: datetime
) -> list[PowerSample]:
    """Power samples in W (raw states only)."""
    state = hass.states.get(entity_id)
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
    factor = POWER_FACTORS.get(unit or "W", 1.0)
    samples = []
    for ts, raw in await async_state_series(hass, entity_id, _states_start(hass, start), end):
        if (value := _float(raw)) is not None:
            samples.append(PowerSample(ts, value * factor))
    return samples


def _durations(series: StateSeries, start: datetime, end: datetime) -> list[tuple[str, float]]:
    """``(state, seconds)`` pieces of a step function within ``[start, end]``."""
    pieces = []
    for index, (ts, state) in enumerate(series):
        until = series[index + 1][0] if index + 1 < len(series) else end
        seconds = (min(until, end) - max(ts, start)).total_seconds()
        if seconds > 0:
            pieces.append((state, seconds))
    return pieces


def share(
    series: StateSeries, start: datetime, end: datetime, predicate: Callable[[str], bool]
) -> float | None:
    """Share of known time in ``[start, end]`` where ``predicate(state)`` holds."""
    pieces = [
        (state, seconds)
        for state, seconds in _durations(series, start, end)
        if state not in ("unknown", "unavailable")
    ]
    total = sum(seconds for _, seconds in pieces)
    if total <= 0:
        return None
    hits = sum(seconds for state, seconds in pieces if predicate(state))
    return hits / total


def numeric_at(series: StateSeries, when: datetime) -> float | None:
    """Last numeric state at or before ``when``."""
    value = None
    for ts, state in series:
        if ts > when:
            break
        if (number := _float(state)) is not None:
            value = number
    return value


def time_weighted_mean(series: StateSeries, start: datetime, end: datetime) -> float | None:
    """Time weighted mean of a numeric state."""
    pieces = [
        (number, seconds)
        for state, seconds in _durations(series, start, end)
        if (number := _float(state)) is not None
    ]
    total = sum(seconds for _, seconds in pieces)
    return sum(n * s for n, s in pieces) / total if total > 0 else None


def zone_names(hass: HomeAssistant, zone_entity_id: str) -> set[str]:
    """States a tracker shows when it is inside the zone."""
    if zone_entity_id == "zone.home":
        return {STATE_HOME}
    names = {zone_entity_id.split(".", 1)[1].lower()}
    if (state := hass.states.get(zone_entity_id)) and (name := state.attributes.get(ATTR_FRIENDLY_NAME)):
        names.add(str(name).lower())
    return names


def in_zone(hass: HomeAssistant, zone_entity_id: str, state: State) -> bool | None:
    """Whether a tracker/person state lies in the zone (by name, else by coordinates)."""
    if state.state in ("unknown", "unavailable"):
        return None
    if state.state.lower() in zone_names(hass, zone_entity_id):
        return True
    zone = hass.states.get(zone_entity_id)
    lat, lon = state.attributes.get(ATTR_LATITUDE), state.attributes.get(ATTR_LONGITUDE)
    if zone is None or lat is None or lon is None:
        return False
    zone_lat, zone_lon = zone.attributes.get(ATTR_LATITUDE), zone.attributes.get(ATTR_LONGITUDE)
    if zone_lat is None or zone_lon is None:
        return False
    meters = location_util.distance(float(lat), float(lon), float(zone_lat), float(zone_lon))
    radius = float(zone.attributes.get(ATTR_RADIUS, 100))
    return meters is not None and meters <= radius + float(state.attributes.get(ATTR_GPS_ACCURACY, 0))


async def async_zone_share(
    hass: HomeAssistant, zone: str, entity_id: str, start: datetime, end: datetime
) -> float | None:
    """Share of ``[start, end]`` a tracker spent in the zone (states incl. coordinates)."""

    def _fetch() -> list[State]:
        return history.state_changes_during_period(
            hass, start, end, entity_id, no_attributes=False, include_start_time_state=True
        ).get(entity_id.lower(), [])

    states = await get_instance(hass).async_add_executor_job(_fetch)
    series: StateSeries = []
    for state in states:
        inside = in_zone(hass, zone, state)
        series.append((max(state.last_changed, start), "unknown" if inside is None else str(inside)))
    return share(series, start, end, lambda s: s == "True")


def is_charging(state: str) -> bool:
    """Whether a charging-status state means "charging"."""
    return state.lower() in CHARGING_STATES


async def async_candidate_signals(
    hass: HomeAssistant,
    *,
    zone: str,
    location_entity: str | None,
    charging_entity: str | None,
    soc_entity: str | None,
    start: datetime,
    end: datetime,
) -> CandidateSignals:
    """Signals of one vehicle during a session."""
    zone_share = charging_share = soc_delta = None
    if location_entity:
        zone_share = await async_zone_share(hass, zone, location_entity, start, end)
    if charging_entity:
        series = await async_state_series(hass, charging_entity, start, end)
        charging_share = share(series, start, end, is_charging)
    if soc_entity:
        series = await async_state_series(hass, soc_entity, start - timedelta(minutes=30), end)
        first = numeric_at(series, start)
        last = numeric_at(series, end)
        if first is not None and last is not None:
            soc_delta = last - first
    return CandidateSignals(zone=zone_share, charging=charging_share, soc_delta=soc_delta)


async def async_price(
    hass: HomeAssistant,
    *,
    price_entity: str | None,
    price_fixed: float | None,
    start: datetime,
    end: datetime,
) -> float | None:
    """Electricity price per kWh during a session."""
    if price_fixed is not None:
        return float(price_fixed)
    if not price_entity:
        return None
    series = await async_state_series(hass, price_entity, start, end)
    return time_weighted_mean(series, start, end) or numeric_at(series, end)


async def async_vehicle_series(
    hass: HomeAssistant,
    *,
    charging_entity: str | None,
    soc_entity: str | None,
    start: datetime,
    end: datetime,
) -> tuple[list[tuple[datetime, bool | None]], list[tuple[datetime, float]], datetime]:
    """Charging status and state of charge of a vehicle.

    Returns ``(charging, soc, states_start)``: the charging status only exists as raw states (from
    ``states_start`` on); the state of charge comes from hourly statistics before that.
    """
    states_start = _states_start(hass, start)
    charging: list[tuple[datetime, bool | None]] = []
    if charging_entity:
        for ts, raw in await async_state_series(hass, charging_entity, states_start, end):
            charging.append((ts, None if raw in ("unknown", "unavailable") else is_charging(raw)))
    soc: list[tuple[datetime, float]] = []
    if soc_entity:
        if start < states_start:

            def _stats() -> list[tuple[datetime, float]]:
                rows = statistics_during_period(
                    hass, start, states_start, {soc_entity}, "hour", None, {"mean"}
                ).get(soc_entity, [])
                return [
                    (dt_util.utc_from_timestamp(row["start"]) + timedelta(minutes=30), float(mean))
                    for row in rows
                    if (mean := row.get("mean")) is not None
                ]

            soc.extend(await get_instance(hass).async_add_executor_job(_stats))
        for ts, raw in await async_state_series(hass, soc_entity, states_start, end):
            if (value := _float(raw)) is not None:
                soc.append((ts, value))
    return charging, soc, states_start


async def async_tracker_at(
    hass: HomeAssistant, entity_id: str, when: datetime
) -> tuple[str | None, float | None, float | None]:
    """State and coordinates of a tracker/person at ``when`` (``None`` if no longer recorded)."""

    def _fetch() -> list[State]:
        return history.state_changes_during_period(
            hass,
            when,
            when + timedelta(seconds=1),
            entity_id,
            no_attributes=False,
            include_start_time_state=True,
        ).get(entity_id.lower(), [])

    states = await get_instance(hass).async_add_executor_job(_fetch)
    if not states or states[0].state in ("unknown", "unavailable"):
        return None, None, None
    state = states[0]
    lat, lon = state.attributes.get(ATTR_LATITUDE), state.attributes.get(ATTR_LONGITUDE)
    return (
        state.state,
        float(lat) if lat is not None else None,
        float(lon) if lon is not None else None,
    )


def current_signals(
    hass: HomeAssistant,
    *,
    zone: str,
    location_entity: str | None,
    charging_entity: str | None,
) -> CandidateSignals:
    """Signals of a vehicle right now (for the live attribution)."""
    zone_share = charging_share = None
    unknown = ("unknown", "unavailable")
    location = hass.states.get(location_entity) if location_entity else None
    if location is not None and (inside := in_zone(hass, zone, location)) is not None:
        zone_share = 1.0 if inside else 0.0
    charging = hass.states.get(charging_entity) if charging_entity else None
    if charging is not None and charging.state not in unknown:
        charging_share = 1.0 if is_charging(charging.state) else 0.0
    return CandidateSignals(zone=zone_share, charging=charging_share)


def entities_of(series_ids: Sequence[str | None]) -> list[str]:
    """Drop empty entity ids."""
    return [e for e in series_ids if e]
