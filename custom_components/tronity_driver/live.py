"""Live charging state of a charge point."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from tronity_driver.reconcile import LoggedSession, attribute_session
from tronity_driver.sessions import MeterSession

from .const import (
    CONF_CHARGING_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_LOCATION_ENTITY,
    CONF_MAX_GAP,
    CONF_MIN_POWER,
    CONF_POWER_ENTITY,
    CONF_ZONE,
)
from .recorder_data import POWER_FACTORS, current_signals, energy_factor


@dataclass(slots=True)
class LiveSession:
    """The session currently running at a charge point."""

    start: datetime
    start_kwh: float | None
    """Meter value at the start (``None`` until the meter reported a valid value)."""
    kwh: float = 0.0
    last_increase: datetime | None = None


class ChargePointTracker:
    """Follows meter (and power) of a charge point to expose a live charging state."""

    def __init__(
        self,
        hass: HomeAssistant,
        subentry: ConfigSubentry,
        options: dict[str, object],
        vehicles: dict[str, ConfigSubentry],
        on_session_end: Callable[[], None],
    ) -> None:
        """Initialize. ``vehicles`` maps TRONITY vehicle ids to the mappings allowed here."""
        self.hass = hass
        self.subentry = subentry
        self.charge_point_id = subentry.subentry_id
        self.energy_entity: str = subentry.data[CONF_ENERGY_ENTITY]
        self.power_entity: str | None = subentry.data.get(CONF_POWER_ENTITY)
        self.zone: str = subentry.data.get(CONF_ZONE) or "zone.home"
        self.min_power_w = float(options[CONF_MIN_POWER])  # type: ignore[arg-type]
        self.max_gap = timedelta(minutes=float(options[CONF_MAX_GAP]))  # type: ignore[arg-type]
        self.vehicles = vehicles
        self._on_session_end = on_session_end
        self._listeners: list[CALLBACK_TYPE] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._last_value: float | None = None
        self._last_ts: datetime | None = None
        self._power_w: float | None = None
        self._power_low_since: datetime | None = None
        self.session: LiveSession | None = None
        self.vehicle_id: str | None = None

    # ------------------------------------------------------------- lifecycle

    @callback
    def async_start(self) -> None:
        """Subscribe to state changes."""
        self._last_value = self._energy_now()
        self._last_ts = dt_util.utcnow()
        if self.power_entity:
            self._power_w = self._power_now()
            if self._power_w is not None and self._power_w >= self.min_power_w:
                self._start_session(dt_util.utcnow())
        watched = [self.energy_entity]
        if self.power_entity:
            watched.append(self.power_entity)
        for mapping in self.vehicles.values():
            watched += [
                e
                for e in (mapping.data.get(CONF_LOCATION_ENTITY), mapping.data.get(CONF_CHARGING_ENTITY))
                if e
            ]
        self._unsubs.append(async_track_state_change_event(self.hass, watched, self._state_changed))
        self._unsubs.append(async_track_time_interval(self.hass, self._tick, timedelta(minutes=1)))

    @callback
    def async_stop(self) -> None:
        """Unsubscribe."""
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Register an entity update callback."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # ---------------------------------------------------------------- state

    @property
    def charging(self) -> bool:
        """Whether the charge point delivers energy right now."""
        return self.session is not None

    @property
    def available(self) -> bool:
        """Whether the meter reports a value."""
        return self._energy_now() is not None

    def _energy_now(self) -> float | None:
        state = self.hass.states.get(self.energy_entity)
        factor = energy_factor(self.hass, self.energy_entity)
        if state is None or factor is None:
            return None
        try:
            return float(state.state) * factor
        except ValueError:
            return None

    def _power_now(self) -> float | None:
        if not self.power_entity or not (state := self.hass.states.get(self.power_entity)):
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        return value * POWER_FACTORS.get(state.attributes.get("unit_of_measurement") or "W", 1.0)

    def _start_session(self, when: datetime) -> None:
        start_kwh = self._last_value if self._last_value is not None else self._energy_now()
        self.session = LiveSession(start=when, start_kwh=start_kwh, last_increase=when)
        self._attribute()

    def _end_session(self) -> None:
        self.session = None
        self.vehicle_id = None
        self._on_session_end()

    def _attribute(self) -> None:
        """Live attribution with the current vehicle signals."""
        if self.session is None:
            self.vehicle_id = None
            return
        signals = {
            vehicle_id: current_signals(
                self.hass,
                zone=self.zone,
                location_entity=mapping.data.get(CONF_LOCATION_ENTITY),
                charging_entity=mapping.data.get(CONF_CHARGING_ENTITY),
            )
            for vehicle_id, mapping in self.vehicles.items()
        }
        now = dt_util.utcnow()
        probe = LoggedSession(
            charge_point_id=self.charge_point_id,
            session=MeterSession(start=self.session.start, end=now, kwh=0.0, profile=()),
            signals=signals,
        )
        self.vehicle_id, _ = attribute_session(probe, list(self.vehicles))

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        now = dt_util.utcnow()
        if entity_id == self.energy_entity:
            self._energy_changed(now)
        elif entity_id == self.power_entity:
            self._power_changed(now)
        elif self.session is not None:
            self._attribute()
        self._notify()

    def _energy_changed(self, now: datetime) -> None:
        value = self._energy_now()
        if value is None:
            return
        previous, previous_ts = self._last_value, self._last_ts
        self._last_value, self._last_ts = value, now
        if self.session is not None and self.session.start_kwh is None:
            self.session.start_kwh = value  # baseline once the meter reports again
        if previous is None or previous_ts is None:
            return
        delta = value - previous
        if delta <= 0:
            if self.session is not None and delta < 0:  # meter reset
                self.session.start_kwh = value - self.session.kwh
            return
        hours = max((now - previous_ts).total_seconds() / 3600, 1 / 3600)
        rate_w = delta / hours * 1000
        if self.session is None:
            if self.power_entity or rate_w < self.min_power_w:
                return
            self.session = LiveSession(start=previous_ts, start_kwh=previous, last_increase=now)
            self._attribute()
        baseline = value if self.session.start_kwh is None else self.session.start_kwh
        self.session.kwh = max(0.0, value - baseline)
        if self.power_entity is None and rate_w >= self.min_power_w:
            self.session.last_increase = now  # standby consumption never keeps a session open

    def _power_changed(self, now: datetime) -> None:
        self._power_w = self._power_now()
        if self._power_w is not None and self._power_w >= self.min_power_w:
            self._power_low_since = None
            if self.session is None:
                self._start_session(now)
        elif self.session is not None and self._power_low_since is None:
            self._power_low_since = now

    @callback
    def _tick(self, now: datetime) -> None:
        """Close sessions that stopped."""
        if self.session is None:
            return
        if self.power_entity:
            if self._power_low_since and now - self._power_low_since >= self.max_gap:
                self._power_low_since = None
                self._end_session()
                self._notify()
            return
        last = self.session.last_increase or self.session.start
        if now - last >= self.max_gap:
            self._end_session()
            self._notify()
