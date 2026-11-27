"""Reconciliation: measured home charging sessions vs. TRONITY home charges."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api.reconcile import (
    CandidateSignals,
    ChargeInput,
    ChargeStatus,
    Coverage,
    LoggedSession,
    ReconcileResult,
    ReconcileSettings,
    UnreimbursedStatus,
    VehicleConfig,
    reconcile,
)
from .api.sessions import SessionSettings, detect_sessions
from .api.vehicle import VehicleCharge, detect_vehicle_charges
from .const import (
    CONF_BACKFILL_DAYS,
    CONF_CHARGING_ENTITY,
    CONF_DEVIATION_KWH,
    CONF_DEVIATION_PERCENT,
    CONF_ENERGY_ENTITY,
    CONF_LOCATION_ENTITY,
    CONF_MAX_GAP,
    CONF_MIN_POWER,
    CONF_MIN_SESSION_KWH,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_SOC_ENTITY,
    CONF_TOLERANCE,
    CONF_TRONITY_WAIT,
    CONF_ZONE,
    DOMAIN,
    EVENT_TYPE_DEVIATION,
    EVENT_TYPE_NOT_REIMBURSED,
    EVENT_TYPE_TRONITY_ONLY,
    LOGGER,
    RECENT_EVENT_AGE,
    RECONCILE_INTERVAL,
    SESSION_RETENTION,
)
from .data import (
    TronityConfigEntry,
    TronityStore,
    allowed_charge_points,
    charge_points,
    contract_start,
    options,
    vehicle_mappings,
)
from .events import async_emit_event, match_payload
from .history import update_archive
from .places import ha_zones, place_for_state
from .recorder_data import (
    async_candidate_signals,
    async_meter_readings,
    async_power_samples,
    async_price,
    async_tracker_at,
    async_vehicle_series,
    energy_factor,
)
from .statistics import update_reconciliation_statistics, update_tronity_statistics

VEHICLE_LOG_INTERVAL = timedelta(minutes=5)


def _parse(value: object) -> datetime | None:
    return dt_util.parse_datetime(value) if isinstance(value, str) else None


class ReconciliationCoordinator(DataUpdateCoordinator[ReconcileResult]):
    """Keeps the session log of every charge point and reconciles it."""

    config_entry: TronityConfigEntry

    def __init__(self, hass: HomeAssistant, entry: TronityConfigEntry, store: TronityStore) -> None:
        """Initialize."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} reconciliation",
            update_interval=RECONCILE_INTERVAL,
        )
        self.store = store
        self.sessions: list[LoggedSession] = []
        self.coverage: dict[str, Coverage] = {}
        self.quality: dict[str, str] = {}
        self.archived: list[str] = []
        opts = options(entry)
        self.session_settings = SessionSettings(
            min_power_w=float(opts[CONF_MIN_POWER]),
            max_gap=timedelta(minutes=float(opts[CONF_MAX_GAP])),
            min_energy_kwh=float(opts[CONF_MIN_SESSION_KWH]),
        )
        self.settings = ReconcileSettings(
            deviation_percent=float(opts[CONF_DEVIATION_PERCENT]),
            deviation_kwh=float(opts[CONF_DEVIATION_KWH]),
            tolerance=timedelta(minutes=float(opts[CONF_TOLERANCE])),
            tronity_wait=timedelta(hours=float(opts[CONF_TRONITY_WAIT])),
            min_energy_kwh=float(opts[CONF_MIN_SESSION_KWH]),
        )
        self.backfill = timedelta(days=float(opts[CONF_BACKFILL_DAYS]))
        self._lock = asyncio.Lock()

    async def _async_update_data(self) -> ReconcileResult:
        async with self._lock:
            return await self._update()

    async def _update(self) -> ReconcileResult:
        entry = self.config_entry
        now = dt_util.utcnow()
        tronity = entry.runtime_data.coordinator.data
        if tronity is not None:
            update_tronity_statistics(self.hass, self.store, tronity)

        cps = charge_points(entry)
        # a removed charge point (e.g. Shelly replaced by a wallbox) keeps its sessions for good
        for cp_id, log in self.store.sessions["charge_points"].items():
            if cp_id not in cps and not log.get("archived_at"):
                log["archived_at"] = now.isoformat()
                self.store.save_sessions()
        self.coverage = {}
        for cp_id in cps:
            try:
                await self._ingest(cp_id, now)
            except Exception:
                # nothing was advanced; the coverage below still reflects what the log contains
                LOGGER.exception("Reading the meter of charge point %s failed", cps[cp_id].title)
        self.archived = []
        for cp_id, log in self.store.sessions["charge_points"].items():
            start, end = _parse(log.get("log_start")), _parse(log.get("processed_until"))
            archived_at = _parse(log.get("archived_at"))
            if archived_at:
                self.archived.append(cp_id)
            if start and end and end > start:
                self.coverage[cp_id] = Coverage(start=start, end=end, active_until=archived_at)
            self.quality[cp_id] = log.get("quality", "state")

        self.sessions = [
            LoggedSession.from_dict(raw)
            for log in self.store.sessions["charge_points"].values()
            for raw in log.get("sessions", [])
        ]
        mappings = vehicle_mappings(entry)
        not_before = contract_start(entry, tronity)
        reported: dict[str, list[VehicleCharge]] = {}
        for vehicle_id, mapping in mappings.items():
            vehicle = tronity.vehicles.get(vehicle_id) if tronity else None
            try:
                await self._ingest_vehicle(
                    vehicle_id, mapping, now, vehicle.battery_kwh if vehicle else None, not_before
                )
            except Exception:
                LOGGER.exception("Reading the charging data of vehicle %s failed", mapping.title)
            log = self.store.sessions.get("vehicles", {}).get(vehicle_id) or {}
            reported[vehicle_id] = [VehicleCharge.from_dict(raw) for raw in log.get("charges", [])]
        vehicles = []
        charges: list[ChargeInput] = []
        if tronity is not None:
            for vehicle_id, mapping in mappings.items():
                card = tronity.home_card(vehicle_id)
                vehicles.append(
                    VehicleConfig(
                        vehicle_id=vehicle_id,
                        charge_point_ids=(*allowed_charge_points(entry, mapping), *self.archived),
                        refund_price=card.price_per_kwh(True) if card else None,
                        synced_until=vehicle.last_sync_at
                        if (vehicle := tronity.vehicles.get(vehicle_id))
                        else None,
                    )
                )
            charges = [
                ChargeInput.from_charge(c, tronity.cards)
                for c in tronity.charges.values()
                if c.vehicle_id in mappings
            ]
        result = reconcile(
            vehicles=vehicles,
            charges=charges,
            sessions=self.sessions,
            coverage=self.coverage,
            now=now,
            tz=dt_util.get_default_time_zone(),
            settings=self.settings,
            charge_point_locations=self._locations(),
            reported_charges=reported,
            not_before=not_before,
        )
        self._emit(result, now, first=self.data is None)
        if tronity is not None:
            update_archive(self.store, tronity, result, reconciled=[v.vehicle_id for v in vehicles])
        if tronity is not None:
            update_reconciliation_statistics(self.hass, self.store, tronity, result, self.sessions, mappings)
        return result

    def _zone_location(self, cp_id: str) -> list[float] | None:
        """``[lat, lon, radius]`` of the zone of an active charge point."""
        zone = self.config_entry.subentries[cp_id].data.get(CONF_ZONE) or "zone.home"
        state = self.hass.states.get(zone)
        if state is None:
            return None
        lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
        if lat is None or lon is None:
            return None
        return [float(lat), float(lon), float(state.attributes.get("radius", 100))]

    def _locations(self) -> dict[str, tuple[float, float, float]]:
        """Where the charge points are (archived ones keep their last known place)."""
        result: dict[str, tuple[float, float, float]] = {}
        for cp_id, log in self.store.sessions["charge_points"].items():
            location = log.get("location")
            if location and len(location) == 3:
                result[cp_id] = (float(location[0]), float(location[1]), float(location[2]))
        return result

    def _meter_ok(self, cp_id: str) -> bool:
        """Whether the meter of a charge point exists and reports energy right now."""
        subentry = self.config_entry.subentries[cp_id]
        energy_entity: str = subentry.data[CONF_ENERGY_ENTITY]
        state = self.hass.states.get(energy_entity)
        valid = state is not None and energy_factor(self.hass, energy_entity) is not None
        issue_id = f"meter_unavailable_{cp_id}"
        if valid:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        else:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="meter_unavailable",
                translation_placeholders={"charge_point": subentry.title, "entity": energy_entity},
            )
        # a temporarily unavailable meter is no error, but nothing can be confirmed for now
        return valid and state is not None and state.state not in ("unknown", "unavailable")

    async def _signals(
        self, cp_id: str, mappings: dict[str, ConfigSubentry], start: datetime, end: datetime
    ) -> dict[str, CandidateSignals]:
        zone = self.config_entry.subentries[cp_id].data.get(CONF_ZONE) or "zone.home"
        return {
            vid: await async_candidate_signals(
                self.hass,
                zone=zone,
                location_entity=m.data.get(CONF_LOCATION_ENTITY),
                charging_entity=m.data.get(CONF_CHARGING_ENTITY),
                soc_entity=m.data.get(CONF_SOC_ENTITY),
                start=start,
                end=end,
            )
            for vid, m in mappings.items()
        }

    async def _ingest(self, cp_id: str, now: datetime) -> None:
        """Append finished sessions of a charge point to its log."""
        entry = self.config_entry
        subentry = entry.subentries[cp_id]
        energy_entity: str = subentry.data[CONF_ENERGY_ENTITY]
        mappings = {
            vid: m for vid, m in vehicle_mappings(entry).items() if cp_id in allowed_charge_points(entry, m)
        }
        existing = self.store.charge_point_log(cp_id)
        zone = subentry.data.get(CONF_ZONE) or "zone.home"
        if existing is not None:
            existing["title"] = subentry.title
            existing["zone"] = zone
            existing.pop("archived_at", None)  # charge point was re-added
            if (location := self._zone_location(cp_id)) and existing.get("location") != location:
                existing["location"] = location
                self.store.save_sessions()
        log = existing or {
            "title": subentry.title,
            "zone": zone,
            "location": self._zone_location(cp_id),
            "log_start": (now - self.backfill).isoformat(),
            "processed_until": (now - self.backfill).isoformat(),
            "sessions": [],
        }
        log_start = _parse(log["log_start"]) or now - self.backfill
        processed = _parse(log["processed_until"]) or log_start
        changed = False

        if self._meter_ok(cp_id) and now - processed > timedelta(minutes=1):
            readings, quality = await async_meter_readings(self.hass, energy_entity, processed, now)
            if readings:
                if existing is None:
                    # the log only covers the time the meter has data for
                    log_start = max(log_start, min(r.ts for r in readings))
                    log["log_start"] = log_start.isoformat()
                power_entity = subentry.data.get(CONF_POWER_ENTITY)
                power = (
                    await async_power_samples(self.hass, power_entity, processed, now)
                    if power_entity and quality == "state"
                    else None
                )
                detection = detect_sessions(
                    readings, now=now, settings=self.session_settings, power=power or None
                )
                ends = [end for s in log["sessions"] if (end := _parse(s["end"])) is not None]
                known_end = max(ends, default=None)
                for session in detection.sessions:
                    if known_end and session.start < known_end:
                        continue
                    price = await async_price(
                        self.hass,
                        price_entity=subentry.data.get(CONF_PRICE_ENTITY),
                        price_fixed=subentry.data.get(CONF_PRICE_FIXED),
                        start=session.start,
                        end=session.end,
                    )
                    logged = LoggedSession(
                        charge_point_id=cp_id,
                        session=session,
                        price=price,
                        signals=await self._signals(cp_id, mappings, session.start, session.end),
                    )
                    log["sessions"].append(logged.as_dict())
                log["processed_until"] = max(processed, detection.resume_at).isoformat()
                if quality == "hour" or "quality" not in log:
                    log["quality"] = quality
                changed = True

        # vehicles mapped after a session was logged: look up their signals once
        for raw in log["sessions"]:
            known = raw.setdefault("signals", {})
            missing = {vid: m for vid, m in mappings.items() if vid not in known}
            if missing:
                start, end = _parse(raw["start"]), _parse(raw["end"])
                if start and end:
                    signals = await self._signals(cp_id, missing, start, end)
                    known.update({vid: sig.as_dict() for vid, sig in signals.items()})
                    changed = True

        # sessions are kept for good (cumulative statistics); old ones only lose their fine profile
        compact_before = now - SESSION_RETENTION
        for raw in log["sessions"]:
            end = _parse(raw["end"])
            if end and end < compact_before and len(raw.get("profile", [])) > 2:
                raw["profile"] = [raw["profile"][0], raw["profile"][-1]]
                changed = True
        if changed or existing is None:
            self.store.set_charge_point_log(cp_id, log)

    async def _ingest_vehicle(
        self,
        vehicle_id: str,
        mapping: ConfigSubentry,
        now: datetime,
        battery_kwh: float | None,
        not_before: datetime | None,
    ) -> None:
        """Append charges the vehicle reported (charging status / state of charge) to its log."""
        charging_entity: str | None = mapping.data.get(CONF_CHARGING_ENTITY)
        soc_entity: str | None = mapping.data.get(CONF_SOC_ENTITY)
        logs: dict[str, Any] = self.store.sessions.setdefault("vehicles", {})
        if not charging_entity and not soc_entity:
            return
        entities = [charging_entity, soc_entity]
        log: dict[str, Any] | None = logs.get(vehicle_id)
        if log is None or log.get("entities") != entities:
            begin = now - self.backfill
            if not_before is not None:
                begin = max(begin, not_before)
            log = {
                "entities": entities,
                "log_start": begin.isoformat(),
                "processed_until": begin.isoformat(),
                "charges": [],
            }
            logs[vehicle_id] = log
            self.store.save_sessions()
        processed = _parse(log["processed_until"]) or now
        if now - processed < VEHICLE_LOG_INTERVAL:
            return
        charging, soc, states_start = await async_vehicle_series(
            self.hass, charging_entity=charging_entity, soc_entity=soc_entity, start=processed, end=now
        )
        found: list[VehicleCharge] = []
        older = [s for s in soc if s[0] < states_start]
        if charging_entity and older:
            # the charging status is gone there; the hourly state of charge still shows charges
            found.extend(detect_vehicle_charges(soc=older, now=states_start, battery_kwh=battery_kwh).charges)
            soc = [s for s in soc if s[0] >= states_start - timedelta(hours=1)]
        detection = detect_vehicle_charges(charging=charging, soc=soc, now=now, battery_kwh=battery_kwh)
        found.extend(detection.charges)
        ends = [end for raw in log["charges"] if (end := _parse(raw["end"])) is not None]
        known_end = max(ends, default=None)
        zones = ha_zones(self.hass)
        location_entity: str | None = mapping.data.get(CONF_LOCATION_ENTITY)
        for detected in sorted(found, key=lambda c: c.start):
            if known_end and detected.start < known_end:
                continue
            charge = detected
            if location_entity:
                state, lat, lon = await async_tracker_at(
                    self.hass, location_entity, detected.start + timedelta(minutes=5)
                )
                charge = detected.with_place(place_for_state(zones, state, lat, lon), lat, lon)
            log["charges"].append(charge.as_dict())
            known_end = charge.end
        log["processed_until"] = max(processed, detection.resume_at).isoformat()
        self.store.save_sessions()

    def _emit(self, result: ReconcileResult, now: datetime, *, first: bool) -> None:
        """Fire events for new findings (silently mark old ones on the first run)."""
        entry = self.config_entry
        for match in result.charges:
            event_type = {
                ChargeStatus.DEVIATION: EVENT_TYPE_DEVIATION,
                ChargeStatus.TRONITY_ONLY: EVENT_TYPE_TRONITY_ONLY,
            }.get(match.status)
            if event_type is None:
                continue
            async_emit_event(
                self.hass,
                entry,
                self.store,
                key=f"{event_type}:{match.charge_id}",
                vehicle_id=match.vehicle_id,
                event_type=event_type,
                data=match_payload(match),
                fire=not first or now - match.end < RECENT_EVENT_AGE,
            )
        for item in result.unreimbursed:
            if item.status is not UnreimbursedStatus.NOT_REIMBURSED:
                continue
            async_emit_event(
                self.hass,
                entry,
                self.store,
                key=f"{EVENT_TYPE_NOT_REIMBURSED}:{item.session_id}",
                vehicle_id=item.vehicle_id,
                event_type=EVENT_TYPE_NOT_REIMBURSED,
                data=match_payload(item),
                fire=not first or now - item.end < RECENT_EVENT_AGE,
            )
