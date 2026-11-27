"""Detect charging sessions from the vehicle's own data (charging status, state of charge).

TRONITY gets its charges from the manufacturer. Home Assistant often has the same vehicle through
another integration (e.g. BMW Connected Drive) with a charging status and the state of charge. Charges
seen there but missing in TRONITY are exactly the ones nobody reimburses. Pure functions without I/O.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any

SOURCE_CHARGING = "charging"
SOURCE_SOC = "soc"


@dataclass(frozen=True, slots=True)
class VehicleChargeSettings:
    """Thresholds of the detection."""

    min_soc_delta: float = 2.0
    """Minimum rise of the state of charge (percentage points) for a charge without charging status."""
    max_gap: timedelta = timedelta(minutes=30)
    """Charging intervals closer than this are one charge."""
    soc_settle: timedelta = timedelta(minutes=45)
    """The vehicle reports the final state of charge up to this long after charging stopped."""
    soc_split: timedelta = timedelta(hours=6)
    """Without charging status: a rise after this long without rising starts a new charge."""
    min_duration: timedelta = timedelta(minutes=3)


@dataclass(frozen=True, slots=True)
class VehicleCharge:
    """A charge the vehicle reported (independent of TRONITY and the meter)."""

    start: datetime
    end: datetime
    source: str
    """``charging`` (charging status) or ``soc`` (rising state of charge only)."""
    soc_start: float | None = None
    soc_end: float | None = None
    kwh: float | None = None
    """Energy that went into the battery, estimated from the state of charge and the capacity."""
    place: str | None = None
    """Zone (id) the vehicle was in; set by the caller."""
    latitude: float | None = None
    longitude: float | None = None

    @property
    def id(self) -> str:
        """Stable identifier."""
        return self.start.isoformat()

    @property
    def soc_delta(self) -> float | None:
        """Rise of the state of charge in percentage points."""
        if self.soc_start is None or self.soc_end is None:
            return None
        return self.soc_end - self.soc_start

    def with_place(
        self, place: str | None, latitude: float | None = None, longitude: float | None = None
    ) -> VehicleCharge:
        """Copy with the location filled in."""
        return replace(self, place=place, latitude=latitude, longitude=longitude)

    def as_dict(self) -> dict[str, Any]:
        """JSON-serialisable representation."""
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "source": self.source,
            "soc_start": self.soc_start,
            "soc_end": self.soc_end,
            "kwh": None if self.kwh is None else round(self.kwh, 4),
            "place": self.place,
            "latitude": self.latitude,
            "longitude": self.longitude,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> VehicleCharge:
        """Inverse of :meth:`as_dict`."""
        return cls(
            start=datetime.fromisoformat(data["start"]),
            end=datetime.fromisoformat(data["end"]),
            source=str(data.get("source") or SOURCE_CHARGING),
            soc_start=data.get("soc_start"),
            soc_end=data.get("soc_end"),
            kwh=data.get("kwh"),
            place=data.get("place"),
            latitude=data.get("latitude"),
            longitude=data.get("longitude"),
        )


@dataclass(frozen=True, slots=True)
class VehicleDetection:
    """Outcome of :func:`detect_vehicle_charges`."""

    charges: list[VehicleCharge]
    """Finished charges."""
    resume_at: datetime
    """Where the next run has to start reading (start of a charge still in progress)."""


def _soc_before(soc: Sequence[tuple[datetime, float]], when: datetime) -> float | None:
    value = None
    for ts, level in soc:
        if ts > when:
            break
        value = level
    return value


def _soc_max(soc: Sequence[tuple[datetime, float]], start: datetime, end: datetime) -> float | None:
    values = [level for ts, level in soc if start <= ts <= end]
    return max(values) if values else None


def _estimate(soc_start: float | None, soc_end: float | None, battery_kwh: float | None) -> float | None:
    if soc_start is None or soc_end is None or not battery_kwh:
        return None
    return max(0.0, soc_end - soc_start) / 100 * battery_kwh


def _charging_intervals(
    charging: Sequence[tuple[datetime, bool | None]], now: datetime, max_gap: timedelta
) -> list[tuple[datetime, datetime]]:
    ordered = sorted(charging, key=lambda s: s[0])
    raw: list[tuple[datetime, datetime]] = []
    for index, (ts, state) in enumerate(ordered):
        if state is not True:
            continue
        until = ordered[index + 1][0] if index + 1 < len(ordered) else now
        if raw and raw[-1][1] >= ts:
            raw[-1] = (raw[-1][0], max(raw[-1][1], until))
        else:
            raw.append((ts, until))
    merged: list[tuple[datetime, datetime]] = []
    for start, end in raw:
        if merged and start - merged[-1][1] <= max_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _soc_intervals(
    soc: Sequence[tuple[datetime, float]], settings: VehicleChargeSettings
) -> list[tuple[datetime, datetime, float, float]]:
    """``(start, end, soc_start, soc_end)`` of stretches with a rising state of charge."""
    result: list[tuple[datetime, datetime, float, float]] = []
    current: list[Any] | None = None  # [start, end, soc_start, soc_end]
    for (prev_ts, prev), (ts, level) in pairwise(soc):
        if level > prev:
            if current is not None and prev_ts - current[1] <= settings.soc_split and prev >= current[3]:
                current[1], current[3] = ts, level
            else:
                if current is not None:
                    result.append((current[0], current[1], current[2], current[3]))
                current = [prev_ts, ts, prev, level]
        elif level < prev and current is not None:
            result.append((current[0], current[1], current[2], current[3]))
            current = None
    if current is not None:
        result.append((current[0], current[1], current[2], current[3]))
    return [r for r in result if r[3] - r[2] >= settings.min_soc_delta]


def detect_vehicle_charges(
    *,
    charging: Sequence[tuple[datetime, bool | None]] = (),
    soc: Sequence[tuple[datetime, float]] = (),
    now: datetime,
    battery_kwh: float | None = None,
    settings: VehicleChargeSettings | None = None,
) -> VehicleDetection:
    """Detect charges from a charging status (``True`` = charging, ``None`` = unknown) and/or the SoC.

    With a charging status, its "charging" intervals are the charges (dropped if the state of charge is
    known and did not rise). Without one, stretches of a rising state of charge are used.
    """
    settings = settings or VehicleChargeSettings()
    levels = sorted(soc, key=lambda s: s[0])
    known_status = [s for s in charging if s[1] is not None]
    final_before = now - max(settings.max_gap, settings.soc_settle)
    charges: list[VehicleCharge] = []
    open_start: datetime | None = None

    if known_status:
        for start, end in _charging_intervals(charging, now, settings.max_gap):
            if end - start < settings.min_duration:
                continue
            if end > final_before:
                open_start = start if open_start is None else min(open_start, start)
                continue
            soc_start = _soc_before(levels, start)
            soc_end = _soc_max(levels, start, end + settings.soc_settle)
            if soc_start is not None and soc_end is not None and soc_end - soc_start < 1.0:
                continue  # "charging" without energy (e.g. preconditioning)
            charges.append(
                VehicleCharge(
                    start=start,
                    end=end,
                    source=SOURCE_CHARGING,
                    soc_start=soc_start,
                    soc_end=soc_end,
                    kwh=_estimate(soc_start, soc_end, battery_kwh),
                )
            )
    else:
        for start, end, soc_start, soc_end in _soc_intervals(levels, settings):
            if end > now - settings.soc_split:
                open_start = start if open_start is None else min(open_start, start)
                continue
            charges.append(
                VehicleCharge(
                    start=start,
                    end=end,
                    source=SOURCE_SOC,
                    soc_start=soc_start,
                    soc_end=soc_end,
                    kwh=_estimate(soc_start, soc_end, battery_kwh),
                )
            )

    horizon = final_before if known_status else now - settings.soc_split
    resume_at = min(open_start, horizon) if open_start else horizon
    return VehicleDetection(charges=charges, resume_at=resume_at)
