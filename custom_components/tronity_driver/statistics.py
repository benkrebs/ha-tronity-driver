"""External long-term statistics (hourly, back-dated to when charging happened)."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.components.recorder.util import get_instance
from homeassistant.const import PERCENTAGE, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter

from tronity_driver.reconcile import ChargeStatus, LoggedSession, ReconcileResult
from tronity_driver.sessions import MeterSession

from .const import DOMAIN
from .data import TronityData, TronityStore

HOUR = timedelta(hours=1)


def statistic_id(vin: str, key: str) -> str:
    """External statistic id of a vehicle."""
    return f"{DOMAIN}:{vin.lower()}_{key}"


def _floor(when: datetime) -> datetime:
    return dt_util.as_utc(when).replace(minute=0, second=0, microsecond=0)


def spread(items: Iterable[tuple[datetime, datetime, float]]) -> dict[datetime, float]:
    """Distribute values evenly over the hours of their interval."""
    hourly: dict[datetime, float] = defaultdict(float)
    for start, end, value in items:
        if not value:
            continue
        duration = (end - start).total_seconds()
        if duration <= 0:
            hourly[_floor(start)] += value
            continue
        hour = _floor(start)
        while hour < end:
            overlap = (min(end, hour + HOUR) - max(start, hour)).total_seconds()
            if overlap > 0:
                hourly[hour] += value * overlap / duration
            hour += HOUR
    return dict(hourly)


def spread_profile(sessions: Iterable[MeterSession]) -> dict[datetime, float]:
    """Hourly energy of measured sessions following their profile."""
    hourly: dict[datetime, float] = defaultdict(float)
    for session in sessions:
        hour = _floor(session.start)
        while hour < session.end:
            energy = session.energy_between(max(hour, session.start), min(hour + HOUR, session.end))
            if energy > 0:
                hourly[hour] += energy
            hour += HOUR
    return dict(hourly)


def _fingerprint(payload: object) -> str:
    return hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def import_sum(
    hass: HomeAssistant,
    store: TronityStore,
    stat_id: str,
    name: str,
    unit: str,
    hourly: dict[datetime, float],
) -> bool:
    """Write a cumulative statistic; returns ``False`` if nothing changed."""
    fingerprint = _fingerprint(sorted((h.isoformat(), round(v, 6)) for h, v in hourly.items()))
    if store.data["stat_hash"].get(stat_id) == fingerprint:
        return False
    previous = {
        parsed
        for h in store.data["stat_hours"].get(stat_id, [])
        if (parsed := dt_util.parse_datetime(h)) is not None
    }
    hours = sorted(set(hourly) | previous)
    total = 0.0
    rows: list[StatisticData] = []
    for hour in hours:
        value = hourly.get(hour, 0.0)
        total += value
        rows.append(StatisticData(start=hour, sum=total, state=value))
    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=name,
        source=DOMAIN,
        statistic_id=stat_id,
        unit_class=EnergyConverter.UNIT_CLASS if unit == UnitOfEnergy.KILO_WATT_HOUR else None,
        unit_of_measurement=unit,
    )
    if rows:
        async_add_external_statistics(hass, metadata, rows)
    store.data["stat_hours"][stat_id] = [h.isoformat() for h in hours]
    store.data["stat_hash"][stat_id] = fingerprint
    store.save()
    return True


def import_mean(
    hass: HomeAssistant,
    store: TronityStore,
    stat_id: str,
    name: str,
    unit: str,
    values: dict[datetime, list[float]],
) -> bool:
    """Write a mean statistic (one value per hour)."""
    fingerprint = _fingerprint(sorted((h.isoformat(), v) for h, v in values.items()))
    if store.data["stat_hash"].get(stat_id) == fingerprint:
        return False
    rows = [
        StatisticData(start=hour, mean=sum(v) / len(v), min=min(v), max=max(v))
        for hour, v in sorted(values.items())
        if v
    ]
    previous = set(store.data["stat_hours"].get(stat_id, []))
    current = {row["start"].isoformat() for row in rows}
    if previous - current:
        # a mean row cannot be emptied; rewrite the statistic without the removed hours
        get_instance(hass).async_clear_statistics([stat_id])
    store.data["stat_hours"][stat_id] = sorted(current)
    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.ARITHMETIC,
        has_sum=False,
        name=name,
        source=DOMAIN,
        statistic_id=stat_id,
        unit_class=None,
        unit_of_measurement=unit,
    )
    if rows:
        async_add_external_statistics(hass, metadata, rows)
    store.data["stat_hash"][stat_id] = fingerprint
    store.save()
    return True


def update_tronity_statistics(hass: HomeAssistant, store: TronityStore, data: TronityData) -> None:
    """Energy, home energy and refund per vehicle from TRONITY charges."""
    currency = data.user.currency
    for vehicle in data.vehicles.values():
        charges = data.charges_of(vehicle.id)
        homes = [c for c in charges if c.is_home(data.cards)]
        import_sum(
            hass,
            store,
            statistic_id(vehicle.vin, "energy"),
            f"{vehicle.name} TRONITY energy",
            UnitOfEnergy.KILO_WATT_HOUR,
            spread((c.start, c.end, c.energy_kwh) for c in charges),
        )
        import_sum(
            hass,
            store,
            statistic_id(vehicle.vin, "home_energy"),
            f"{vehicle.name} TRONITY home energy",
            UnitOfEnergy.KILO_WATT_HOUR,
            spread((c.start, c.end, c.energy_kwh) for c in homes),
        )
        import_sum(
            hass,
            store,
            statistic_id(vehicle.vin, "refund"),
            f"{vehicle.name} TRONITY refund",
            currency,
            spread((c.start, c.end, c.cost or 0.0) for c in homes),
        )


def update_reconciliation_statistics(
    hass: HomeAssistant,
    store: TronityStore,
    data: TronityData,
    result: ReconcileResult,
    sessions: list[LoggedSession],
    vehicle_ids: Iterable[str],
) -> None:
    """Measured energy and deviations per mapped vehicle."""
    by_id = {s.id: s for s in sessions}
    currency = data.user.currency
    for vehicle_id in vehicle_ids:
        vehicle = data.vehicles.get(vehicle_id)
        if vehicle is None:
            continue
        assigned = [
            by_id[a.session_id].session
            for a in result.sessions
            if a.vehicle_id == vehicle_id and a.session_id in by_id
        ]
        import_sum(
            hass,
            store,
            statistic_id(vehicle.vin, "measured_home_energy"),
            f"{vehicle.name} measured home energy",
            UnitOfEnergy.KILO_WATT_HOUR,
            spread_profile(assigned),
        )
        matched = [
            m
            for m in result.charges
            if m.vehicle_id == vehicle_id
            and m.status in (ChargeStatus.OK, ChargeStatus.DEVIATION)
            and m.delta_kwh is not None
        ]
        deviation_kwh: dict[datetime, float] = defaultdict(float)
        deviation_cost: dict[datetime, float] = defaultdict(float)
        deviation_pct: dict[datetime, list[float]] = defaultdict(list)
        for match in matched:
            hour = _floor(match.end)
            deviation_kwh[hour] += match.delta_kwh or 0.0
            deviation_cost[hour] += match.delta_cost or 0.0
            if match.delta_percent is not None:
                deviation_pct[hour].append(round(match.delta_percent, 3))
        import_sum(
            hass,
            store,
            statistic_id(vehicle.vin, "deviation_energy"),
            f"{vehicle.name} deviation energy",
            UnitOfEnergy.KILO_WATT_HOUR,
            dict(deviation_kwh),
        )
        import_sum(
            hass,
            store,
            statistic_id(vehicle.vin, "deviation_cost"),
            f"{vehicle.name} deviation cost",
            currency,
            dict(deviation_cost),
        )
        import_mean(
            hass,
            store,
            statistic_id(vehicle.vin, "deviation_percent"),
            f"{vehicle.name} deviation per charge",
            PERCENTAGE,
            dict(deviation_pct),
        )
