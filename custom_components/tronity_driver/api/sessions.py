"""Detect charging sessions from cumulative energy-meter readings.

Works with raw state changes of a meter (e.g. a Shelly ``total energy`` sensor, updated whenever
the value changes) as well as with hourly statistics (one reading per hour). An optional power
series gives exact session boundaries.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any


@dataclass(frozen=True, slots=True)
class Reading:
    """Cumulative meter value (kWh) at a point in time."""

    ts: datetime
    kwh: float


@dataclass(frozen=True, slots=True)
class PowerSample:
    """Power (W) from ``ts`` until the next sample."""

    ts: datetime
    watts: float


@dataclass(frozen=True, slots=True)
class SessionSettings:
    """Thresholds of the session detection."""

    min_power_w: float = 300.0
    max_gap: timedelta = timedelta(minutes=20)
    min_energy_kwh: float = 0.5
    profile_resolution: timedelta = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class MeterSession:
    """A charging session measured by a meter."""

    start: datetime
    end: datetime
    kwh: float
    profile: tuple[tuple[datetime, float], ...] = field(repr=False)
    """Cumulative energy since ``start`` (first point ``(start, 0)``, last ``(end, kwh)``)."""

    @property
    def id(self) -> str:
        """Stable identifier."""
        return self.start.isoformat()

    @property
    def duration(self) -> timedelta:
        """Session length."""
        return self.end - self.start

    def energy_at(self, when: datetime) -> float:
        """Energy delivered between ``start`` and ``when`` (linear interpolation)."""
        if when <= self.start or not self.profile:
            return 0.0
        if when >= self.end:
            return self.kwh
        previous = self.profile[0]
        for point in self.profile[1:]:
            if point[0] >= when:
                span = (point[0] - previous[0]).total_seconds()
                if span <= 0:
                    return point[1]
                ratio = (when - previous[0]).total_seconds() / span
                return previous[1] + (point[1] - previous[1]) * ratio
            previous = point
        return self.kwh

    def energy_between(self, start: datetime, end: datetime) -> float:
        """Energy delivered within ``[start, end]``."""
        if end <= start:
            return 0.0
        return max(0.0, self.energy_at(end) - self.energy_at(start))

    def as_dict(self) -> dict[str, Any]:
        """JSON-serialisable representation."""
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "kwh": round(self.kwh, 4),
            "profile": [[ts.isoformat(), round(kwh, 4)] for ts, kwh in self.profile],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MeterSession:
        """Inverse of :meth:`as_dict`."""
        return cls(
            start=datetime.fromisoformat(data["start"]),
            end=datetime.fromisoformat(data["end"]),
            kwh=float(data["kwh"]),
            profile=tuple((datetime.fromisoformat(ts), float(kwh)) for ts, kwh in data.get("profile", [])),
        )


@dataclass(frozen=True, slots=True)
class DetectionResult:
    """Outcome of :func:`detect_sessions`."""

    sessions: list[MeterSession]
    """Finished sessions (above the minimum energy)."""
    open_session: MeterSession | None
    """Session still in progress (not yet final)."""
    resume_at: datetime
    """Where the next detection run has to start reading."""


def clean_series(readings: Iterable[Reading]) -> list[Reading]:
    """Return a monotonic cumulative series starting at 0.

    A decrease is either a short glitch (the value comes back, e.g. ``1234 → 0 → 1234``) or a meter
    reset (``total_increasing`` semantics, e.g. ``100 → 2 → 3``). That is decided with the next
    reading: after a reset the value after the drop counts as consumption.
    """
    ordered = sorted(readings, key=lambda r: r.ts)
    result: list[Reading] = []
    total = 0.0
    previous: float | None = None
    before_drop: float | None = None
    pending = 0.0
    for reading in ordered:
        if previous is None:
            previous = reading.kwh
            result.append(Reading(reading.ts, 0.0))
            continue
        delta = reading.kwh - previous
        if delta < 0:
            if before_drop is None:
                before_drop = previous
            pending = reading.kwh  # consumption since a possible reset
            delta = 0.0
        elif before_drop is not None:
            if reading.kwh >= before_drop - 0.001:
                delta = reading.kwh - before_drop  # glitch: the value came back
            else:
                delta += pending  # real reset
            before_drop = None
            pending = 0.0
        previous = reading.kwh
        total += delta
        if result and result[-1].ts == reading.ts:
            result[-1] = Reading(reading.ts, total)
        else:
            result.append(Reading(reading.ts, total))
    return result


def _value_at(series: Sequence[Reading], when: datetime) -> float:
    """Interpolate a cleaned series."""
    if not series:
        return 0.0
    if when <= series[0].ts:
        return series[0].kwh
    for previous, current in pairwise(series):
        if current.ts >= when:
            span = (current.ts - previous.ts).total_seconds()
            if span <= 0:
                return current.kwh
            ratio = (when - previous.ts).total_seconds() / span
            return previous.kwh + (current.kwh - previous.kwh) * ratio
    return series[-1].kwh


def _build_session(
    series: Sequence[Reading], start: datetime, end: datetime, resolution: timedelta
) -> MeterSession:
    base = _value_at(series, start)
    points: list[tuple[datetime, float]] = [(start, 0.0)]
    for reading in series:
        if start < reading.ts < end and reading.ts - points[-1][0] >= resolution:
            points.append((reading.ts, max(0.0, reading.kwh - base)))
    total = max(0.0, _value_at(series, end) - base)
    if points[-1][0] == end:
        points[-1] = (end, total)
    else:
        points.append((end, total))
    # keep the profile monotonic
    monotonic: list[tuple[datetime, float]] = []
    level = 0.0
    for ts, kwh in points:
        level = max(level, min(kwh, total))
        monotonic.append((ts, level))
    return MeterSession(start=start, end=end, kwh=total, profile=tuple(monotonic))


def _intervals_from_increments(
    series: Sequence[Reading], settings: SessionSettings
) -> tuple[list[tuple[datetime, datetime]], list[Reading]]:
    """Charging intervals derived from the meter alone.

    A meter that only reports changes shows the start of a session as one increment spread over the
    whole idle period before it. That increment is moved to the real start, extrapolated with the
    power of the following increment; the returned synthetic readings describe this.
    """
    intervals: list[tuple[datetime, datetime]] = []
    synthetic: list[Reading] = []
    min_kw = settings.min_power_w / 1000
    current: list[datetime] | None = None
    for index in range(1, len(series)):
        previous, reading = series[index - 1], series[index]
        delta = reading.kwh - previous.kwh
        hours = (reading.ts - previous.ts).total_seconds() / 3600
        if delta <= 0 or hours <= 0:
            continue
        if delta / hours < min_kw:
            continue  # standby or other small consumers never extend a session
        if current is not None and previous.ts - current[1] <= settings.max_gap:
            current[1] = reading.ts
            continue
        if current is not None:
            intervals.append((current[0], current[1]))
        start = previous.ts
        if index >= 2:
            before = series[index - 2]
            lead = previous.kwh - before.kwh
            if lead > 0:
                start = max(before.ts, previous.ts - timedelta(hours=lead / (delta / hours)))
                if start > before.ts:
                    synthetic.append(Reading(start, before.kwh))
        current = [start, reading.ts]
    if current is not None:
        intervals.append((current[0], current[1]))
    return intervals, synthetic


def _intervals_from_power(
    power: Sequence[PowerSample], settings: SessionSettings, now: datetime
) -> list[tuple[datetime, datetime]]:
    """Charging intervals where the power is at or above the threshold."""
    ordered = sorted(power, key=lambda p: p.ts)
    raw: list[tuple[datetime, datetime]] = []
    for index, sample in enumerate(ordered):
        if sample.watts < settings.min_power_w:
            continue
        until = ordered[index + 1].ts if index + 1 < len(ordered) else now
        if raw and raw[-1][1] >= sample.ts:
            raw[-1] = (raw[-1][0], max(raw[-1][1], until))
        else:
            raw.append((sample.ts, until))
    merged: list[tuple[datetime, datetime]] = []
    for start, end in raw:
        if merged and start - merged[-1][1] <= settings.max_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def detect_sessions(
    readings: Iterable[Reading],
    *,
    now: datetime,
    settings: SessionSettings | None = None,
    power: Sequence[PowerSample] | None = None,
) -> DetectionResult:
    """Detect charging sessions.

    Sessions whose end lies more than ``max_gap`` before ``now`` are final. The returned ``resume_at`` is
    the start of the open session, or ``now - max_gap`` – read again from there on the next run.
    """
    settings = settings or SessionSettings()
    series = clean_series(readings)
    horizon = now - settings.max_gap
    if power:
        intervals = _intervals_from_power(power, settings, now)
    else:
        intervals, synthetic = _intervals_from_increments(series, settings)
        if synthetic:
            series = sorted([*series, *synthetic], key=lambda r: r.ts)

    finished: list[MeterSession] = []
    open_session: MeterSession | None = None
    for start, end in intervals:
        session = _build_session(series, start, end, settings.profile_resolution)
        if end >= horizon:
            open_session = session
            continue
        if session.kwh >= settings.min_energy_kwh:
            finished.append(session)

    resume_at = open_session.start if open_session else horizon
    return DetectionResult(sessions=finished, open_session=open_session, resume_at=resume_at)
