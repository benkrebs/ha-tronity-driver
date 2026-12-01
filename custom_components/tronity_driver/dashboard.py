"""Data for the dashboard card (websocket API)."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from typing import Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .api import ChargeCategory
from .api.reconcile import ChargeMatch
from .const import CONF_DEVIATION_PERCENT, CONF_ZONE, DOMAIN
from .data import (
    TronityConfigEntry,
    allowed_charge_points,
    charge_points,
    contract_start,
    month_key,
    month_start,
    options,
    vehicle_mappings,
)
from .history import archive
from .places import ha_zones, place_of, zone_place

WS_DASHBOARD = f"{DOMAIN}/dashboard"
WS_REFRESH = f"{DOMAIN}/refresh"
WS_VEHICLES = f"{DOMAIN}/vehicles"


def _loaded_entries(hass: HomeAssistant) -> list[TronityConfigEntry]:
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and entry.runtime_data.coordinator.data
    ]


def _r(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def find_vehicle(
    hass: HomeAssistant, vin: str | None, entity_id: str | None
) -> tuple[TronityConfigEntry, str] | None:
    """Config entry and VIN for a VIN or for any entity of a vehicle device."""
    if not vin and entity_id:
        entity = er.async_get(hass).async_get(entity_id)
        if entity and entity.platform == DOMAIN:
            vin = entity.unique_id.split("_", 1)[0]
    for entry in _loaded_entries(hass):
        data = entry.runtime_data.coordinator.data
        vehicles = list(data.vehicles.values())
        if vin is None and vehicles:
            return entry, vehicles[0].vin
        if any(v.vin == vin for v in vehicles):
            assert vin is not None
            return entry, vin
    return None


def vehicle_list(hass: HomeAssistant) -> list[dict[str, Any]]:
    """All vehicles of all accounts (for the card editor)."""
    return [
        {
            "vin": vehicle.vin,
            "name": vehicle.name,
            "model": vehicle.model,
            "in_portal": vehicle.id not in entry.runtime_data.coordinator.data.retired,
            "config_entry_id": entry.entry_id,
        }
        for entry in _loaded_entries(hass)
        for vehicle in entry.runtime_data.coordinator.data.vehicles.values()
    ]


def _charge_points(entry: TronityConfigEntry) -> dict[str, dict[str, Any]]:
    """Charge points by id, including replaced ones (they keep their sessions)."""
    result: dict[str, dict[str, Any]] = {}
    for cp_id, log in entry.runtime_data.store.sessions.get("charge_points", {}).items():
        result[cp_id] = {
            "id": cp_id,
            "title": log.get("title") or cp_id,
            "place": zone_place(log.get("zone")),
            "archived": bool(log.get("archived_at")),
        }
    for cp_id, subentry in charge_points(entry).items():
        result[cp_id] = {
            "id": cp_id,
            "title": subentry.title,
            "place": zone_place(subentry.data.get(CONF_ZONE)),
            "archived": False,
        }
    return result


def _cp_of(session_id: str | None) -> str | None:
    """Charge point id of a logged session id (``<charge point>:<start>``)."""
    return session_id.split(":", 1)[0] if session_id else None


DIAGNOSIS_MARGIN = timedelta(hours=3)
"""Sessions this close to the matching window of an unmeasured charge are shown as candidates."""


def _diagnosis(
    entry: TronityConfigEntry, match: dict[str, Any], vehicle_id: str, names: dict[str, str]
) -> dict[str, Any] | None:
    """Why a home charge has no (or no complete) measurement: window, nearby sessions, coverage."""
    low = dt_util.parse_datetime(match.get("window_start") or "")
    high = dt_util.parse_datetime(match.get("window_end") or "")
    if low is None or high is None:
        return None
    runtime = entry.runtime_data
    result = runtime.reconciliation.data
    sessions = []
    for session in result.sessions if result else []:
        if session.end < low - DIAGNOSIS_MARGIN or session.start > high + DIAGNOSIS_MARGIN:
            continue
        owner = None
        if session.vehicle_id is not None:
            owner = "self" if session.vehicle_id == vehicle_id else "other"
        sessions.append(
            {
                "charge_point": session.charge_point_id,
                "start": session.start.isoformat(),
                "end": session.end.isoformat(),
                "kwh": _r(session.kwh),
                "vehicle": owner,
                "vehicle_name": names.get(session.vehicle_id or ""),
                "reason": session.reason,
                "in_window": session.start < high and session.end > low,
            }
        )
    coverage = runtime.reconciliation.coverage
    gaps = [
        {"charge_point": cp_id, "until": cov.end.isoformat()}
        for cp_id, cov in coverage.items()
        if cov.relevant(low, high) and not cov.covers(low, high)
    ]
    return {
        "window_start": low.isoformat(),
        "window_end": high.isoformat(),
        "sessions": sorted(sessions, key=lambda s: s["start"]),
        "coverage_gaps": gaps,
    }


def _power(kwh: float | None, hours: float | None) -> float | None:
    """Average power in kW (``None`` for implausible durations)."""
    if not kwh or not hours or hours < 0.05:
        return None
    return kwh / hours


def _hours_between(start: str | None, end: str | None) -> float | None:
    begin, finish = dt_util.parse_datetime(start or ""), dt_util.parse_datetime(end or "")
    if begin is None or finish is None:
        return None
    return (finish - begin).total_seconds() / 3600


def build_dashboard(
    hass: HomeAssistant, entry: TronityConfigEntry, vin: str, months: int = 13, charges: int = 20
) -> dict[str, Any]:
    """Everything the card shows for one vehicle."""
    runtime = entry.runtime_data
    data = runtime.coordinator.data
    vehicle = data.vehicle_by_vin(vin)
    if vehicle is None:
        raise KeyError(vin)
    now = dt_util.utcnow()
    since = contract_start(entry, data)
    since_key = month_key(since) if since else None
    store_archive = archive(runtime.store)
    recon_months: dict[str, dict[str, Any]] = {
        key: row
        for key, row in store_archive["months"].get(vin, {}).items()
        if since_key is None or key >= since_key
    }
    recon_charges: dict[str, dict[str, Any]] = store_archive["charges"]
    cps = _charge_points(entry)
    logged = {s.id: s for s in runtime.reconciliation.sessions}

    # TRONITY figures per month, from the (never pruned) charge cache; charges before the contract
    # start do not count
    tronity: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    vehicle_charges = [c for c in data.charges_of(vehicle.id) if since is None or c.start >= since]
    for charge in vehicle_charges:
        bucket = tronity[month_key(charge.start)]
        bucket["charges"] += 1
        bucket["energy_kwh"] += charge.energy_kwh
        bucket["hours"] += charge.duration.total_seconds() / 3600
        if charge.is_home(data.cards):
            bucket["home_charges"] += 1
            bucket["home_kwh"] += charge.energy_kwh
            bucket["refund"] += charge.cost or 0.0
            if charge.kwh:
                bucket["home_battery_kwh"] += charge.kwh
                bucket["home_billed_with_battery"] += charge.energy_kwh

    # measured losses: energy from the meter vs. energy that reached the battery (OEM data)
    measured_losses: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for charge in vehicle_charges:
        match = recon_charges.get(charge.id)
        if match and match.get("status") in ("ok", "deviation") and charge.kwh and match.get("ha_kwh"):
            bucket = measured_losses[month_key(charge.start)]
            bucket["battery_kwh"] += charge.kwh
            bucket["measured_kwh"] += float(match["ha_kwh"])

    # energy of other vehicles (sessions without evidence) at the charge points this vehicle uses
    result = runtime.reconciliation.data
    mapping = vehicle_mappings(entry).get(vehicle.id)
    own_cps = {*allowed_charge_points(entry, mapping), *runtime.reconciliation.archived} if mapping else set()

    def other_kwh(key: str) -> float | None:
        if result is None or not own_cps:
            return None
        return sum(result.charge_point_month(cp, key).unassigned_kwh for cp in own_cps)

    def month_row(key: str) -> dict[str, Any]:
        t = tronity.get(key, {})
        r = recon_months.get(key, {})
        battery = t.get("home_battery_kwh", 0.0)
        loss = measured_losses.get(key, {})
        return {
            "month": key,
            "charges": int(t.get("charges", 0)),
            "home_charges": int(t.get("home_charges", 0)),
            "energy_kwh": _r(t.get("energy_kwh", 0.0)),
            "home_kwh": _r(t.get("home_kwh", 0.0)),
            "refund": _r(t.get("refund", 0.0), 2),
            "hours": _r(t.get("hours", 0.0), 1),
            "matched_battery_kwh": _r(loss.get("battery_kwh")),
            "loss_percent": _r((t.get("home_billed_with_battery", 0.0) / battery - 1) * 100, 1)
            if battery
            else None,
            "home_battery_kwh": _r(battery),
            "home_billed_with_battery_kwh": _r(t.get("home_billed_with_battery", 0.0)),
            "measured_loss_percent": _r((loss["measured_kwh"] / loss["battery_kwh"] - 1) * 100, 1)
            if loss.get("battery_kwh")
            else None,
            "other_vehicles_kwh": _r(other_kwh(key)),
            "measured_kwh": _r(r.get("measured_kwh")),
            "measured_sessions": r.get("measured_sessions"),
            "matched_tronity_kwh": _r(r.get("matched_tronity_kwh")),
            "matched_measured_kwh": _r(r.get("matched_ha_kwh")),
            "deviation_kwh": _r(r.get("deviation_kwh")),
            "deviation_percent": _r(r.get("deviation_percent"), 2),
            "deviation_cost": _r(r.get("deviation_cost"), 2),
            "not_reimbursed_count": r.get("not_reimbursed_count"),
            "not_reimbursed_kwh": _r(r.get("not_reimbursed_kwh")),
            "not_reimbursed_cost": _r(r.get("not_reimbursed_cost"), 2),
            "tronity_missing_count": r.get("tronity_missing_count"),
            "tronity_missing_kwh": _r(r.get("tronity_missing_kwh")),
            "actual_cost": _r(r.get("actual_cost"), 2),
            "balance": _r(r.get("balance"), 2),
            "status_counts": r.get("status_counts") or {},
        }

    current = month_key(now)
    if months <= 0:  # all months since the first charge (or the contract start)
        keys_all = sorted({*tronity, *recon_months, *([since_key] if since_key else [])})
        first = keys_all[0] if keys_all else current
        months = max(1, (int(current[:4]) - int(first[:4])) * 12 + int(current[5:]) - int(first[5:]) + 1)
    first_shown = month_key(month_start(now, -(months - 1)))
    keys = sorted({*tronity, *recon_months, current})
    by_key = {k: month_row(k) for k in keys if k >= first_shown}
    # fill gaps so charts get a continuous axis
    filled, cursor = [], month_start(now, -(months - 1))
    for _ in range(months):
        key = month_key(cursor)
        filled.append(by_key.get(key) or month_row(key))
        cursor = month_start(cursor, 1)

    def t_sum(field: str) -> float:
        return sum(bucket.get(field, 0.0) for bucket in tronity.values())

    def r_sum(field: str) -> float:
        return sum(row.get(field) or 0.0 for row in recon_months.values())

    matched_measured = r_sum("matched_ha_kwh")
    totals = {
        "refund": _r(t_sum("refund"), 2),
        "home_kwh": _r(t_sum("home_kwh")),
        "energy_kwh": _r(t_sum("energy_kwh")),
        "home_charges": int(t_sum("home_charges")),
        "charges": int(t_sum("charges")),
        "measured_kwh": _r(r_sum("measured_kwh")),
        "deviation_kwh": _r(r_sum("deviation_kwh")),
        "deviation_cost": _r(r_sum("deviation_cost"), 2),
        "deviation_percent": _r(r_sum("deviation_kwh") / matched_measured * 100, 2)
        if matched_measured
        else None,
        "not_reimbursed_kwh": _r(r_sum("not_reimbursed_kwh")),
        "not_reimbursed_cost": _r(r_sum("not_reimbursed_cost"), 2),
        "since": since_key or (keys[0] if keys else current),
    }

    zones = ha_zones(hass)
    names = {v.id: v.name for v in data.vehicles.values()}
    recent = []
    for charge in reversed(vehicle_charges[-charges:] if charges else []):
        match = recon_charges.get(charge.id, {})
        category = data.category(charge)
        place = place_of(zones, charge.latitude, charge.longitude)
        if place is None and category is ChargeCategory.HOME:
            place = "home"
        sessions = [logged[sid] for sid in match.get("session_ids") or [] if sid in logged]
        hours = charge.duration.total_seconds() / 3600
        measured_kw = _power(
            sum(s.kwh for s in sessions), sum(s.session.duration.total_seconds() for s in sessions) / 3600
        )
        tronity_kw = charge.avg_kw if charge.avg_kw else _power(charge.kwh or charge.energy_kwh, hours)
        recent.append(
            {
                "place": place,
                # charged at home, but TRONITY did not apply the home rate → nothing is reimbursed
                "billing_missing": place == "home" and category is not ChargeCategory.HOME,
                "id": charge.id,
                "start": charge.start.isoformat(),
                "end": charge.end.isoformat(),
                "category": category.value,
                "location": str(charge.address) if charge.address else None,
                "soc_start": charge.start_level,
                "soc_end": charge.end_level,
                "kwh": _r(charge.energy_kwh),
                "battery_kwh": _r(charge.kwh),
                "cost": _r(charge.cost, 2),
                "ac": charge.ac,
                "duration_h": _r(hours, 2),
                "avg_kw": _r(charge.avg_kw, 2),
                "max_kw": _r(charge.max_kw, 2),
                "measured_kw": _r(measured_kw, 2),
                "power_kw": _r(measured_kw or tronity_kw, 2),
                "power_source": "meter" if measured_kw else ("tronity" if tronity_kw else None),
                "charge_point": _cp_of(match["session_ids"][0]) if match.get("session_ids") else None,
                "status": match.get("status"),
                "measured_kwh": match.get("ha_kwh"),
                "deviation_kwh": match.get("delta_kwh"),
                "deviation_percent": match.get("delta_percent"),
                "deviation_cost": match.get("delta_cost"),
                "diagnosis": _diagnosis(entry, match, vehicle.id, names)
                if match.get("status") in ("tronity_only", "no_data")
                else None,
            }
        )

    synced = vehicle.last_sync_at.isoformat() if vehicle.last_sync_at else None
    since_iso = since.isoformat() if since else ""
    unreimbursed = sorted(
        (
            dict(u)
            for u in store_archive["unreimbursed"].values()
            if u.get("vin") == vin and u.get("start", "") >= since_iso
        ),
        key=lambda u: u.get("start", ""),
        reverse=True,
    )[:500]
    for item in unreimbursed:
        # sessions after TRONITY's last sync with the manufacturer cannot be in TRONITY yet
        item["tronity_pending"] = bool(synced and item.get("end", "") > synced)
        cp = cps.get(item.get("charge_point_id") or "")
        item["charge_point"] = item.get("charge_point_id")
        item["place"] = cp["place"] if cp else "home"
        item["power_kw"] = _r(_power(item.get("kwh"), _hours_between(item.get("start"), item.get("end"))), 2)

    # charges the vehicle reported (HA) that TRONITY does not have
    reported_all = [
        r
        for r in store_archive["vehicle_charges"].values()
        if r.get("vin") == vin and r.get("start", "") >= since_iso
    ]
    reported = []
    for raw in sorted(reported_all, key=lambda r: r.get("start", ""), reverse=True):
        if raw.get("status") not in ("missing", "waiting"):
            continue
        item = dict(raw)
        if item.get("place") is None:
            item["place"] = place_of(zones, item.get("latitude"), item.get("longitude"))
        item["charge_point"] = item.get("charge_point_id")
        item["tronity_pending"] = bool(synced and item.get("end", "") > synced)
        item["power_kw"] = _r(_power(item.get("kwh"), _hours_between(item.get("start"), item.get("end"))), 2)
        reported.append(item)
        if len(reported) >= 500:
            break
    vehicle_log = runtime.store.sessions.get("vehicles", {}).get(vehicle.id) or {}

    # live state
    live: dict[str, Any] = {"charging": False}
    for tracker in runtime.trackers.values():
        if tracker.session and tracker.vehicle_id == vehicle.id:
            live = {
                "charging": True,
                "charge_point": tracker.subentry.title,
                "since": tracker.session.start.isoformat(),
                "kwh": _r(tracker.session.kwh),
            }
    state, state_match = result.home_charging_state(vehicle.id) if result else (None, None)
    state_item = None
    if state_match is not None:
        state_item = {
            "type": "charge" if isinstance(state_match, ChargeMatch) else "missing",
            "id": state_match.charge_id if isinstance(state_match, ChargeMatch) else state_match.session_id,
            "start": state_match.start.isoformat(),
            "end": state_match.end.isoformat(),
        }
    card = data.home_card(vehicle.id)
    mapped = mapping is not None

    return {
        "vehicle": {
            "vin": vehicle.vin,
            "name": vehicle.name,
            "manufacturer": vehicle.manufacturer,
            "model": vehicle.model,
            "fleet": vehicle.fleet_name,
            "battery_kwh": vehicle.battery_kwh,
            "last_sync": synced,
            "in_portal": vehicle.id not in data.retired,
            "reconciled": mapped,
        },
        "currency": data.user.currency,
        "deviation_threshold": float(options(entry)[CONF_DEVIATION_PERCENT]),
        "tariff": card.price_per_kwh(True) if card else None,
        "contract_start": since.date().isoformat() if since else None,
        "state": "charging" if live["charging"] else (state.value if state else None),
        "live": live,
        "state_item": None if live["charging"] else state_item,
        "current_month": month_row(current),
        "previous_month": month_row(month_key(month_start(now, -1))),
        "months": filled,
        "totals": totals,
        "charges": recent,
        "not_reimbursed": unreimbursed,
        "vehicle_charges": reported,
        "vehicle_detection": {
            "enabled": bool(vehicle_log),
            "since": vehicle_log.get("log_start"),
            "matched": sum(1 for r in reported_all if r.get("status") == "matched"),
        },
        "charge_points": [cp for cp in cps.values() if not mapped or cp["id"] in own_cps or cp["archived"]],
        "zones": [{"id": z["id"], "name": z["name"], "icon": z["icon"]} for z in zones],
        "tronity_synced_until": synced,
        "updated": data.fetched_at.isoformat(),
    }


_DASHBOARD_PARAMS: dict[vol.Marker | str, Any] = {
    vol.Optional("vin"): str,
    vol.Optional("entity_id"): str,
    vol.Optional("months", default=13): vol.All(int, vol.Range(min=0, max=600)),
    vol.Optional("charges", default=20): vol.All(int, vol.Range(min=0, max=5000)),
}


@websocket_api.websocket_command({vol.Required("type"): WS_DASHBOARD, **_DASHBOARD_PARAMS})
@callback
def ws_dashboard(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the dashboard data of a vehicle."""
    found = find_vehicle(hass, msg.get("vin"), msg.get("entity_id"))
    if found is None:
        connection.send_error(msg["id"], "not_found", "No TRONITY vehicle found")
        return
    entry, vin = found
    connection.send_result(msg["id"], build_dashboard(hass, entry, vin, msg["months"], msg["charges"]))


@websocket_api.websocket_command({vol.Required("type"): WS_REFRESH, **_DASHBOARD_PARAMS})
@websocket_api.async_response
async def ws_refresh(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read the portal, reconcile and return the fresh dashboard data."""
    found = find_vehicle(hass, msg.get("vin"), msg.get("entity_id"))
    if found is None:
        connection.send_error(msg["id"], "not_found", "No TRONITY vehicle found")
        return
    entry, vin = found
    runtime = entry.runtime_data
    await runtime.coordinator.async_refresh()
    await runtime.reconciliation.async_refresh()
    if not runtime.coordinator.last_update_success:
        connection.send_error(msg["id"], "refresh_failed", str(runtime.coordinator.last_exception or ""))
        return
    connection.send_result(msg["id"], build_dashboard(hass, entry, vin, msg["months"], msg["charges"]))


@websocket_api.websocket_command({vol.Required("type"): WS_VEHICLES})
@callback
def ws_vehicles(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """List the vehicles (card editor)."""
    connection.send_result(msg["id"], vehicle_list(hass))


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the websocket commands."""
    websocket_api.async_register_command(hass, ws_dashboard)
    websocket_api.async_register_command(hass, ws_refresh)
    websocket_api.async_register_command(hass, ws_vehicles)
