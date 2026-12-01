"""Reconcile TRONITY home charges against energy measured at home.

Pure functions without I/O. Inputs are TRONITY charges and meter sessions (with per-vehicle signals such
as "was in the zone", "was charging", "SoC increase"); the output says per home charge how much energy
was measured, the deviation, and which measured energy TRONITY did not reimburse.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, tzinfo
from enum import StrEnum
from typing import Any

from .models import Card, Charge
from .sessions import MeterSession
from .vehicle import VehicleCharge


class ChargeStatus(StrEnum):
    """Reconciliation status of a TRONITY home charge."""

    OK = "ok"
    DEVIATION = "deviation"
    TRONITY_ONLY = "tronity_only"
    NO_DATA = "no_data"


class UnreimbursedStatus(StrEnum):
    """Status of measured energy without a matching TRONITY home charge."""

    WAITING = "waiting"
    NOT_REIMBURSED = "not_reimbursed"


class VehicleChargeStatus(StrEnum):
    """Status of a charge the vehicle reported, compared with TRONITY."""

    MATCHED = "matched"
    """TRONITY has a charge of the vehicle at that time."""
    MEASURED = "measured"
    """Measured at a charge point and already listed as unreimbursed energy."""
    MISSING = "missing"
    """TRONITY has no charge at that time."""
    WAITING = "waiting"
    """TRONITY cannot have it yet (not synchronised or still within the waiting time)."""


class HomeChargingState(StrEnum):
    """State of the most recent home charging process of a vehicle."""

    CHARGING = "charging"
    WAITING = "waiting"
    OK = "ok"
    DEVIATION = "deviation"
    NOT_REIMBURSED = "not_reimbursed"
    TRONITY_ONLY = "tronity_only"
    NO_DATA = "no_data"


@dataclass(frozen=True, slots=True)
class ReconcileSettings:
    """Thresholds of the reconciliation."""

    deviation_percent: float = 10.0
    deviation_kwh: float = 0.5
    tolerance: timedelta = timedelta(minutes=10)
    tronity_wait: timedelta = timedelta(hours=12)
    min_energy_kwh: float = 0.5


@dataclass(frozen=True, slots=True)
class CandidateSignals:
    """What Home Assistant knows about a vehicle during a session (``None`` = unknown)."""

    zone: float | None = None
    """Share of the session the vehicle was in the charge point's zone (0..1)."""
    charging: float | None = None
    """Share of the session the vehicle reported "charging" (0..1)."""
    soc_delta: float | None = None
    """State-of-charge increase in percentage points."""

    def as_dict(self) -> dict[str, float | None]:
        """JSON-serialisable representation."""
        return {"zone": self.zone, "charging": self.charging, "soc_delta": self.soc_delta}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CandidateSignals:
        """Inverse of :meth:`as_dict`."""
        return cls(zone=data.get("zone"), charging=data.get("charging"), soc_delta=data.get("soc_delta"))


@dataclass(frozen=True, slots=True)
class LoggedSession:
    """A meter session of a charge point, with price and vehicle signals."""

    charge_point_id: str
    session: MeterSession
    price: float | None = None
    """Electricity price per kWh during the session (for actual cost)."""
    signals: Mapping[str, CandidateSignals] = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Unique id across charge points."""
        return f"{self.charge_point_id}:{self.session.id}"

    @property
    def start(self) -> datetime:
        """Session start."""
        return self.session.start

    @property
    def end(self) -> datetime:
        """Session end."""
        return self.session.end

    @property
    def kwh(self) -> float:
        """Measured energy."""
        return self.session.kwh

    def as_dict(self) -> dict[str, Any]:
        """JSON-serialisable representation."""
        return {
            **self.session.as_dict(),
            "charge_point_id": self.charge_point_id,
            "price": self.price,
            "signals": {vid: sig.as_dict() for vid, sig in self.signals.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LoggedSession:
        """Inverse of :meth:`as_dict`."""
        return cls(
            charge_point_id=str(data["charge_point_id"]),
            session=MeterSession.from_dict(data),
            price=data.get("price"),
            signals={
                vid: CandidateSignals.from_dict(sig) for vid, sig in (data.get("signals") or {}).items()
            },
        )


@dataclass(frozen=True, slots=True)
class Coverage:
    """Time range for which the session log of a charge point is complete."""

    start: datetime
    end: datetime
    active_until: datetime | None = None
    """When the charge point was removed (e.g. replaced by a wallbox); ``None`` while in use."""

    def covers(self, start: datetime, end: datetime) -> bool:
        """Whether ``[start, end]`` lies inside the covered range."""
        return self.start <= start and end <= self.end

    def relevant(self, start: datetime, end: datetime) -> bool:
        """Whether the charge point existed during ``[start, end]``."""
        return self.start < end and (self.active_until is None or self.active_until > start)


@dataclass(frozen=True, slots=True)
class VehicleConfig:
    """A TRONITY vehicle that takes part in the reconciliation."""

    vehicle_id: str
    charge_point_ids: tuple[str, ...] = ()
    """Charge points the vehicle may use; empty means all."""
    refund_price: float | None = None
    """Fallback reimbursement price per kWh (active home rate)."""
    synced_until: datetime | None = None
    """Last data sync of TRONITY with the manufacturer; later sessions cannot be in TRONITY yet."""

    def may_use(self, charge_point_id: str) -> bool:
        """Whether the vehicle may charge at the charge point."""
        return not self.charge_point_ids or charge_point_id in self.charge_point_ids


@dataclass(frozen=True, slots=True)
class ChargeInput:
    """A TRONITY charge reduced to what the reconciliation needs."""

    id: str
    vehicle_id: str
    start: datetime
    end: datetime
    kwh: float
    is_home: bool
    cost: float | None = None
    price: float | None = None
    latitude: float | None = None
    longitude: float | None = None

    @classmethod
    def from_charge(cls, charge: Charge, cards: Mapping[str, Card]) -> ChargeInput:
        """Build from a parsed charge and the rate map."""
        price = charge.price_per_kwh
        if price is None and charge.card_id and (card := cards.get(charge.card_id)):
            price = card.price_per_kwh(charge.ac)
        return cls(
            id=charge.id,
            vehicle_id=charge.vehicle_id,
            start=charge.start,
            end=charge.end,
            kwh=charge.energy_kwh,
            is_home=charge.is_home(cards),
            cost=charge.cost,
            price=price,
            latitude=charge.latitude,
            longitude=charge.longitude,
        )


@dataclass(slots=True)
class ChargeMatch:
    """Reconciliation result of one TRONITY home charge."""

    charge_id: str
    vehicle_id: str
    start: datetime
    end: datetime
    window_start: datetime
    window_end: datetime
    tronity_kwh: float
    status: ChargeStatus
    ha_kwh: float | None = None
    delta_kwh: float | None = None
    """TRONITY minus measured (positive: TRONITY reimburses more than measured)."""
    delta_percent: float | None = None
    """``delta_kwh`` relative to the measured energy."""
    delta_cost: float | None = None
    refund: float | None = None
    actual_cost: float | None = None
    session_ids: list[str] = field(default_factory=list)


@dataclass(slots=True)
class UnreimbursedEnergy:
    """Measured energy of a vehicle that no TRONITY home charge covers."""

    session_id: str
    vehicle_id: str
    charge_point_id: str
    start: datetime
    end: datetime
    kwh: float
    status: UnreimbursedStatus
    cost: float | None = None
    """Value of the energy at the reimbursement price."""
    hint: str | None = None
    """``geofence`` if TRONITY has a charge without home rate at the charge point at that time."""
    tronity_charge_id: str | None = None
    evidence: list[str] = field(default_factory=list)
    """Why the session belongs to the vehicle: ``tronity``, ``charging``, ``soc``."""
    soc_delta: float | None = None


@dataclass(slots=True)
class VehicleChargeMatch:
    """A charge reported by the vehicle and what TRONITY and the meters know about it."""

    vehicle_id: str
    start: datetime
    end: datetime
    source: str
    status: VehicleChargeStatus
    soc_start: float | None = None
    soc_end: float | None = None
    kwh: float | None = None
    """Estimated energy into the battery."""
    place: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    tronity_charge_id: str | None = None
    session_id: str | None = None
    """Overlapping measured session of the vehicle."""
    charge_point_id: str | None = None
    measured_kwh: float | None = None

    @property
    def id(self) -> str:
        """Unique id."""
        return f"{self.vehicle_id}:{self.start.isoformat()}"


@dataclass(slots=True)
class SessionAssignment:
    """Which vehicle a session was attributed to."""

    session_id: str
    charge_point_id: str
    start: datetime
    end: datetime
    kwh: float
    vehicle_id: str | None
    reason: str
    matched_kwh: float = 0.0
    actual_cost: float | None = None
    evidence: list[str] = field(default_factory=list)


@dataclass(slots=True)
class VehicleMonth:
    """Monthly reconciliation figures of a vehicle."""

    month: str
    home_charges: int = 0
    tronity_home_kwh: float = 0.0
    refund: float = 0.0
    matched_charges: int = 0
    matched_tronity_kwh: float = 0.0
    matched_ha_kwh: float = 0.0
    deviation_kwh: float = 0.0
    deviation_cost: float = 0.0
    deviation_percent: float | None = None
    status_counts: dict[str, int] = field(default_factory=dict)
    not_reimbursed_count: int = 0
    not_reimbursed_kwh: float = 0.0
    not_reimbursed_cost: float = 0.0
    waiting_count: int = 0
    tronity_missing_count: int = 0
    """Charges the vehicle reported that are missing in TRONITY."""
    tronity_missing_kwh: float = 0.0
    measured_sessions: int = 0
    measured_kwh: float = 0.0
    actual_cost: float | None = None
    balance: float | None = None
    """Refund minus actual cost (only with a configured electricity price)."""


@dataclass(slots=True)
class ChargePointMonth:
    """Monthly figures of a charge point."""

    month: str
    sessions: int = 0
    kwh: float = 0.0
    unassigned_sessions: int = 0
    unassigned_kwh: float = 0.0
    actual_cost: float | None = None


@dataclass(slots=True)
class ReconcileResult:
    """Everything :func:`reconcile` computed."""

    charges: list[ChargeMatch] = field(default_factory=list)
    unreimbursed: list[UnreimbursedEnergy] = field(default_factory=list)
    sessions: list[SessionAssignment] = field(default_factory=list)
    vehicle_charges: list[VehicleChargeMatch] = field(default_factory=list)
    vehicle_months: dict[str, dict[str, VehicleMonth]] = field(default_factory=dict)
    charge_point_months: dict[str, dict[str, ChargePointMonth]] = field(default_factory=dict)

    def vehicle_month(self, vehicle_id: str, month: str) -> VehicleMonth:
        """Figures of a month (empty if nothing happened)."""
        return self.vehicle_months.get(vehicle_id, {}).get(month) or VehicleMonth(month=month)

    def charge_point_month(self, charge_point_id: str, month: str) -> ChargePointMonth:
        """Figures of a month (empty if nothing happened)."""
        return self.charge_point_months.get(charge_point_id, {}).get(month) or ChargePointMonth(month=month)

    def last_match(self, vehicle_id: str, *, matched_only: bool = False) -> ChargeMatch | None:
        """Most recent home charge result of a vehicle."""
        matches = [
            m
            for m in self.charges
            if m.vehicle_id == vehicle_id
            and (not matched_only or m.status in (ChargeStatus.OK, ChargeStatus.DEVIATION))
        ]
        return max(matches, key=lambda m: m.end) if matches else None

    def last_session(self, charge_point_id: str) -> SessionAssignment | None:
        """Most recent finished session of a charge point."""
        sessions = [s for s in self.sessions if s.charge_point_id == charge_point_id]
        return max(sessions, key=lambda s: s.end) if sessions else None

    def home_charging_state(
        self, vehicle_id: str
    ) -> tuple[HomeChargingState | None, ChargeMatch | UnreimbursedEnergy | None]:
        """State of the latest home charging process (without the live ``charging`` state)."""
        candidates: list[tuple[datetime, HomeChargingState, ChargeMatch | UnreimbursedEnergy]] = []
        for match in self.charges:
            if match.vehicle_id == vehicle_id:
                candidates.append((match.end, HomeChargingState(match.status.value), match))
        for item in self.unreimbursed:
            if item.vehicle_id == vehicle_id:
                candidates.append((item.end, HomeChargingState(item.status.value), item))
        if not candidates:
            return None, None
        _, state, latest = max(candidates, key=lambda c: c[0])
        return state, latest

    def as_dict(self) -> dict[str, Any]:
        """JSON-serialisable representation."""
        data: dict[str, Any] = jsonable(asdict(self))
        return data


def jsonable(value: Any) -> Any:
    """Convert datetimes/enums/floats in nested structures to JSON-friendly values."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    return value


def month_key(when: datetime, tz: tzinfo) -> str:
    """``YYYY-MM`` of ``when`` in ``tz``."""
    return when.astimezone(tz).strftime("%Y-%m")


def _overlap(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> float:
    return max(0.0, (min(a_end, b_end) - max(a_start, b_start)).total_seconds())


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def _merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _windows(charges: Sequence[ChargeInput], tolerance: timedelta) -> dict[str, tuple[datetime, datetime]]:
    """Matching window per home charge, split halfway towards neighbouring charges."""
    ordered = sorted(charges, key=lambda c: c.start)
    windows: dict[str, tuple[datetime, datetime]] = {}
    for index, charge in enumerate(ordered):
        if not charge.is_home:
            continue
        low = charge.start - tolerance
        high = charge.end + tolerance
        # split halfway towards the neighbours; for overlapping charges this lies inside the
        # overlap, so no energy is counted twice
        if index > 0:
            previous = ordered[index - 1]
            low = max(low, previous.end + (charge.start - previous.end) / 2)
        if index + 1 < len(ordered):
            following = ordered[index + 1]
            high = min(high, charge.end + (following.start - charge.end) / 2)
        windows[charge.id] = (low, max(low, high))
    return windows


GEOCODING_SLACK_M = 250.0
"""TRONITY's geocoded charge positions scatter a bit around the real place."""

MIN_TRONITY_OVERLAP = 0.5
"""Share of a session a TRONITY charge of the vehicle must cover to count as evidence."""


def attribute_session(
    session: LoggedSession,
    candidates: Iterable[str],
    tronity_overlap: Mapping[str, float] | None = None,
    elsewhere: Mapping[str, float] | None = None,
) -> tuple[str | None, str]:
    """Pick the vehicle that charged during ``session``.

    TRONITY records every charge of its vehicles (from the manufacturer's data), so a measured session
    only belongs to a vehicle with *positive evidence*: a TRONITY charge of that vehicle covering most of
    the session *at this charge point*, a "charging" status or a rising state of charge. A TRONITY charge
    of the vehicle at another place (e.g. at work) at the same time rules the vehicle out. Being parked
    at home is not enough – another car (not in TRONITY) may use the same charge point.

    Returns ``(vehicle_id, reason)``; ``vehicle_id`` is ``None`` for sessions of other vehicles or when
    the evidence is ambiguous. With a single candidate that was ruled out, the reason names the rule:
    ``charging_elsewhere`` (TRONITY charge at another place), ``away`` (zone signal), ``discharging``
    (state of charge fell) or ``not_charging`` (charging status); otherwise ``no_evidence``.
    """
    tronity_overlap = tronity_overlap or {}
    elsewhere = elsewhere or {}
    candidates = list(candidates)
    scored: list[tuple[float, str]] = []
    excluded: list[str] = []
    for vehicle_id in candidates:
        signals = session.signals.get(vehicle_id, CandidateSignals())
        overlap = tronity_overlap.get(vehicle_id, 0.0)
        charging = signals.charging is not None and signals.charging > 0.0
        soc_rising = signals.soc_delta is not None and signals.soc_delta >= 1.0
        in_tronity = overlap >= MIN_TRONITY_OVERLAP
        if elsewhere.get(vehicle_id, 0.0) >= MIN_TRONITY_OVERLAP:
            excluded.append("charging_elsewhere")  # TRONITY saw the vehicle charging at another place
        elif signals.zone is not None and signals.zone <= 0.0:
            excluded.append("away")  # known to be elsewhere
        elif signals.soc_delta is not None and signals.soc_delta <= -1.0:
            excluded.append("discharging")
        elif signals.charging is not None and signals.charging <= 0.0 and not (soc_rising or in_tronity):
            excluded.append("not_charging")  # reported "not charging" and nothing else says otherwise
        elif not (charging or soc_rising or in_tronity):
            excluded.append("no_evidence")  # probably another vehicle
        else:
            excluded.append("")
        if excluded[-1]:
            continue
        score = 3.0 * overlap
        score += 2.0 * (signals.charging or 0.0)
        score += 2.0 if soc_rising else 0.0
        score += 1.0 * (signals.zone or 0.0)
        scored.append((score, vehicle_id))
    if not scored:
        return None, excluded[0] if len(candidates) == 1 else "no_evidence"
    if len(scored) == 1:
        return scored[0][1], "evidence"
    scored.sort(reverse=True)
    if scored[0][0] - scored[1][0] >= 0.5:
        return scored[0][1], "signals"
    return None, "ambiguous"


def reconcile(
    *,
    vehicles: Sequence[VehicleConfig],
    charges: Sequence[ChargeInput],
    sessions: Sequence[LoggedSession],
    coverage: Mapping[str, Coverage],
    now: datetime,
    tz: tzinfo,
    settings: ReconcileSettings | None = None,
    charge_point_locations: Mapping[str, tuple[float, float, float]] | None = None,
    reported_charges: Mapping[str, Sequence[VehicleCharge]] | None = None,
    not_before: datetime | None = None,
) -> ReconcileResult:
    """Reconcile home charges of ``vehicles`` against measured ``sessions``.

    ``charge_point_locations`` maps charge points to ``(latitude, longitude, radius_m)`` so TRONITY charges
    can be placed at (or away from) a charge point. ``reported_charges`` are charges the vehicles reported
    themselves (per vehicle id); those without a TRONITY charge are reported as missing. Everything that
    started before ``not_before`` (e.g. the start of the reimbursement contract) is ignored.
    """
    settings = settings or ReconcileSettings()
    result = ReconcileResult()
    configs = {v.vehicle_id: v for v in vehicles}
    if not_before is not None:
        charges = [c for c in charges if c.start >= not_before]
        sessions = [s for s in sessions if s.start >= not_before]

    charges_by_vehicle: dict[str, list[ChargeInput]] = defaultdict(list)
    for charge in charges:
        if charge.vehicle_id in configs:
            charges_by_vehicle[charge.vehicle_id].append(charge)
    windows: dict[str, tuple[datetime, datetime]] = {}
    for vehicle_charges in charges_by_vehicle.values():
        windows.update(_windows(vehicle_charges, settings.tolerance))
    locations = charge_point_locations or {}

    def placement(charge: ChargeInput, charge_point_id: str) -> bool | None:
        """Whether a charge happened at the charge point (``None`` = unknown)."""
        if charge.is_home:
            return True
        location = locations.get(charge_point_id)
        if location is None or charge.latitude is None or charge.longitude is None:
            return None
        lat, lon, radius = location
        return distance_m(lat, lon, charge.latitude, charge.longitude) <= radius + GEOCODING_SLACK_M

    def share(logged: LoggedSession, charges_: Iterable[ChargeInput]) -> float:
        intervals = _merge([(c.start - settings.tolerance, c.end + settings.tolerance) for c in charges_])
        duration = max(logged.session.duration.total_seconds(), 1.0)
        return min(1.0, sum(_overlap(logged.start, logged.end, a, b) for a, b in intervals) / duration)

    # 1. attribute sessions
    assigned: dict[str, list[LoggedSession]] = defaultdict(list)
    assignments: dict[str, SessionAssignment] = {}
    for logged in sorted(sessions, key=lambda s: s.start):
        candidates = [v.vehicle_id for v in vehicles if v.may_use(logged.charge_point_id)]
        overlap: dict[str, float] = {}
        away: dict[str, float] = {}
        for vid in candidates:
            vehicle_charges = charges_by_vehicle.get(vid, [])
            here = [c for c in vehicle_charges if placement(c, logged.charge_point_id) is not False]
            there = [c for c in vehicle_charges if placement(c, logged.charge_point_id) is False]
            overlap[vid] = share(logged, here)
            away[vid] = share(logged, there)
        chosen, reason = attribute_session(logged, candidates, overlap, away)
        evidence: list[str] = []
        if chosen:
            signals = logged.signals.get(chosen, CandidateSignals())
            if overlap.get(chosen, 0.0) >= MIN_TRONITY_OVERLAP:
                evidence.append("tronity")
            if signals.charging:
                evidence.append("charging")
            if signals.soc_delta is not None and signals.soc_delta >= 1.0:
                evidence.append("soc")
        assignment = SessionAssignment(
            session_id=logged.id,
            charge_point_id=logged.charge_point_id,
            start=logged.start,
            end=logged.end,
            kwh=logged.kwh,
            vehicle_id=chosen,
            reason=reason,
            actual_cost=logged.kwh * logged.price if logged.price is not None else None,
            evidence=evidence,
        )
        assignments[logged.id] = assignment
        result.sessions.append(assignment)
        if chosen:
            assigned[chosen].append(logged)

    # 2. match home charges
    for vehicle_id, vehicle_charges in charges_by_vehicle.items():
        config = configs[vehicle_id]
        allowed_cps = [cp for cp in coverage if config.may_use(cp)]
        for charge in sorted(vehicle_charges, key=lambda c: c.start):
            if not charge.is_home:
                continue
            low, high = windows[charge.id]
            match = ChargeMatch(
                charge_id=charge.id,
                vehicle_id=vehicle_id,
                start=charge.start,
                end=charge.end,
                window_start=low,
                window_end=high,
                tronity_kwh=charge.kwh,
                status=ChargeStatus.NO_DATA,
                refund=charge.cost,
            )
            result.charges.append(match)
            measured = 0.0
            cost = 0.0
            cost_known = True
            for logged in assigned.get(vehicle_id, []):
                energy = logged.session.energy_between(low, high)
                if energy <= 0:
                    continue
                measured += energy
                assignments[logged.id].matched_kwh += energy
                match.session_ids.append(logged.id)
                if logged.price is None:
                    cost_known = False
                else:
                    cost += energy * logged.price
            relevant = [coverage[cp] for cp in allowed_cps if coverage[cp].relevant(low, high)]
            covered = bool(relevant) and all(c.covers(low, high) for c in relevant)
            if not covered:
                continue  # NO_DATA: a charge point the vehicle may have used lacks complete data
            match.ha_kwh = measured
            match.actual_cost = cost if cost_known and match.session_ids else None
            if measured < settings.min_energy_kwh:
                match.status = (
                    ChargeStatus.TRONITY_ONLY if charge.kwh >= settings.min_energy_kwh else ChargeStatus.OK
                )
                continue
            delta = charge.kwh - measured
            match.delta_kwh = delta
            match.delta_percent = delta / measured * 100
            price = charge.price if charge.price is not None else config.refund_price
            match.delta_cost = delta * price if price is not None else None
            deviates = (
                abs(match.delta_percent) > settings.deviation_percent and abs(delta) > settings.deviation_kwh
            )
            match.status = ChargeStatus.DEVIATION if deviates else ChargeStatus.OK

    # 3. measured energy without TRONITY home charge
    for vehicle_id, vehicle_sessions in assigned.items():
        config = configs[vehicle_id]
        others = [c for c in charges_by_vehicle.get(vehicle_id, []) if not c.is_home]
        for logged in vehicle_sessions:
            unmatched = logged.kwh - assignments[logged.id].matched_kwh
            if unmatched < settings.min_energy_kwh:
                continue
            pending_sync = config.synced_until is not None and logged.end > config.synced_until
            status = (
                UnreimbursedStatus.WAITING
                if pending_sync or now < logged.end + settings.tronity_wait
                else UnreimbursedStatus.NOT_REIMBURSED
            )
            geofence = next(
                (
                    c
                    for c in others
                    if placement(c, logged.charge_point_id) is not False
                    and _overlap(
                        logged.start,
                        logged.end,
                        c.start - settings.tolerance,
                        c.end + settings.tolerance,
                    )
                    > 0
                ),
                None,
            )
            result.unreimbursed.append(
                UnreimbursedEnergy(
                    session_id=logged.id,
                    vehicle_id=vehicle_id,
                    charge_point_id=logged.charge_point_id,
                    start=logged.start,
                    end=logged.end,
                    kwh=unmatched,
                    status=status,
                    cost=unmatched * config.refund_price if config.refund_price is not None else None,
                    hint="geofence" if geofence else ("tronity_not_synced" if pending_sync else None),
                    tronity_charge_id=geofence.id if geofence else None,
                    evidence=list(assignments[logged.id].evidence),
                    soc_delta=logged.signals.get(vehicle_id, CandidateSignals()).soc_delta,
                )
            )

    # 4. charges the vehicles reported themselves
    unreimbursed_by_vehicle: dict[str, list[UnreimbursedEnergy]] = defaultdict(list)
    for item in result.unreimbursed:
        unreimbursed_by_vehicle[item.vehicle_id].append(item)
    for vehicle_id, reported in (reported_charges or {}).items():
        if vehicle_id not in configs:
            continue
        for vcharge in sorted(reported, key=lambda c: c.start):
            if not_before is not None and vcharge.start < not_before:
                continue
            result.vehicle_charges.append(
                _match_vehicle_charge(
                    vcharge,
                    configs[vehicle_id],
                    charges_by_vehicle.get(vehicle_id, []),
                    assigned.get(vehicle_id, []),
                    unreimbursed_by_vehicle.get(vehicle_id, []),
                    now,
                    settings,
                )
            )

    _aggregate(result, tz)
    return result


def _match_vehicle_charge(
    vcharge: VehicleCharge,
    config: VehicleConfig,
    tronity: Sequence[ChargeInput],
    sessions: Sequence[LoggedSession],
    unreimbursed: Sequence[UnreimbursedEnergy],
    now: datetime,
    settings: ReconcileSettings,
) -> VehicleChargeMatch:
    low, high = vcharge.start - settings.tolerance, vcharge.end + settings.tolerance
    match = VehicleChargeMatch(
        vehicle_id=config.vehicle_id,
        start=vcharge.start,
        end=vcharge.end,
        source=vcharge.source,
        status=VehicleChargeStatus.MISSING,
        soc_start=vcharge.soc_start,
        soc_end=vcharge.soc_end,
        kwh=vcharge.kwh,
        place=vcharge.place,
        latitude=vcharge.latitude,
        longitude=vcharge.longitude,
    )
    overlapping = [s for s in sessions if _overlap(low, high, s.start, s.end) > 0]
    if overlapping:
        best = max(overlapping, key=lambda s: _overlap(low, high, s.start, s.end))
        match.session_id = best.id
        match.charge_point_id = best.charge_point_id
        match.measured_kwh = sum(s.kwh for s in overlapping)
    candidates = [c for c in tronity if _overlap(low, high, c.start, c.end) > 0]
    if candidates:
        best_charge = max(candidates, key=lambda c: _overlap(low, high, c.start, c.end))
        match.status = VehicleChargeStatus.MATCHED
        match.tronity_charge_id = best_charge.id
        return match
    open_item = next((u for u in unreimbursed if _overlap(low, high, u.start, u.end) > 0), None)
    if open_item is not None:
        match.status = VehicleChargeStatus.MEASURED
        match.session_id = open_item.session_id
        match.charge_point_id = open_item.charge_point_id
        return match
    pending = config.synced_until is not None and vcharge.end > config.synced_until
    if pending or now < vcharge.end + settings.tronity_wait:
        match.status = VehicleChargeStatus.WAITING
    return match


def _aggregate(result: ReconcileResult, tz: tzinfo) -> None:
    vehicle_months: dict[str, dict[str, VehicleMonth]] = defaultdict(dict)

    def vmonth(vehicle_id: str, when: datetime) -> VehicleMonth:
        key = month_key(when, tz)
        months = vehicle_months[vehicle_id]
        if key not in months:
            months[key] = VehicleMonth(month=key)
        return months[key]

    for match in result.charges:
        summary = vmonth(match.vehicle_id, match.start)
        summary.home_charges += 1
        summary.tronity_home_kwh += match.tronity_kwh
        summary.refund += match.refund or 0.0
        summary.status_counts[match.status.value] = summary.status_counts.get(match.status.value, 0) + 1
        if match.status in (ChargeStatus.OK, ChargeStatus.DEVIATION) and match.ha_kwh:
            summary.matched_charges += 1
            summary.matched_tronity_kwh += match.tronity_kwh
            summary.matched_ha_kwh += match.ha_kwh
            summary.deviation_kwh += match.delta_kwh or 0.0
            summary.deviation_cost += match.delta_cost or 0.0
    for item in result.unreimbursed:
        summary = vmonth(item.vehicle_id, item.start)
        if item.status is UnreimbursedStatus.WAITING:
            summary.waiting_count += 1
            continue
        summary.not_reimbursed_count += 1
        summary.not_reimbursed_kwh += item.kwh
        summary.not_reimbursed_cost += item.cost or 0.0
    for vcharge in result.vehicle_charges:
        if vcharge.status is not VehicleChargeStatus.MISSING:
            continue
        summary = vmonth(vcharge.vehicle_id, vcharge.start)
        summary.tronity_missing_count += 1
        summary.tronity_missing_kwh += vcharge.kwh or 0.0
    for session in result.sessions:
        if session.vehicle_id is None:
            continue
        summary = vmonth(session.vehicle_id, session.start)
        summary.measured_sessions += 1
        summary.measured_kwh += session.kwh
        if session.actual_cost is not None:
            summary.actual_cost = (summary.actual_cost or 0.0) + session.actual_cost
    for months in vehicle_months.values():
        for summary in months.values():
            if summary.matched_ha_kwh > 0:
                summary.deviation_percent = summary.deviation_kwh / summary.matched_ha_kwh * 100
            if summary.actual_cost is not None:
                summary.balance = summary.refund - summary.actual_cost
    result.vehicle_months = dict(vehicle_months)

    cp_months: dict[str, dict[str, ChargePointMonth]] = defaultdict(dict)
    for session in result.sessions:
        key = month_key(session.start, tz)
        cp_summary = cp_months[session.charge_point_id].setdefault(key, ChargePointMonth(month=key))
        cp_summary.sessions += 1
        cp_summary.kwh += session.kwh
        if session.vehicle_id is None:
            cp_summary.unassigned_sessions += 1
            cp_summary.unassigned_kwh += session.kwh
        if session.actual_cost is not None:
            cp_summary.actual_cost = (cp_summary.actual_cost or 0.0) + session.actual_cost
    result.charge_point_months = dict(cp_months)
