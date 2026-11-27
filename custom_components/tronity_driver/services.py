"""Actions of the TRONITY Driver integration."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

import probatio as vol
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_get_config_entry
from homeassistant.util import dt as dt_util

from .api import ChargeCategory
from .api.reconcile import jsonable
from .const import DOMAIN
from .data import TronityConfigEntry, month_key
from .events import charge_payload, match_payload

SERVICE_REFRESH = "refresh"
SERVICE_GET_CHARGES = "get_charges"
SERVICE_GET_RECONCILIATION = "get_reconciliation"

ATTR_START = "start"
ATTR_END = "end"
ATTR_VIN = "vin"
ATTR_CATEGORY = "category"

_BASE = {
    vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
}
_RANGE = {
    **_BASE,
    vol.Optional(ATTR_START): cv.datetime,
    vol.Optional(ATTR_END): cv.datetime,
    vol.Optional(ATTR_VIN): cv.string,
}
REFRESH_SCHEMA = vol.Schema(_BASE)
GET_CHARGES_SCHEMA = vol.Schema(
    {**_RANGE, vol.Optional(ATTR_CATEGORY): vol.In([c.value for c in ChargeCategory])}
)
GET_RECONCILIATION_SCHEMA = vol.Schema(_RANGE)


def _entry(hass: HomeAssistant, call: ServiceCall) -> TronityConfigEntry:
    entry: TronityConfigEntry = async_get_config_entry(hass, DOMAIN, call.data.get(ATTR_CONFIG_ENTRY_ID))
    return entry


def _range(call: ServiceCall) -> tuple[datetime | None, datetime | None]:
    start = call.data.get(ATTR_START)
    end = call.data.get(ATTR_END)
    return (
        dt_util.as_utc(start) if start else None,
        dt_util.as_utc(end) if end else None,
    )


def _inside(when: datetime, start: datetime | None, end: datetime | None) -> bool:
    return (start is None or when >= start) and (end is None or when <= end)


async def _refresh(call: ServiceCall) -> None:
    entry = _entry(call.hass, call)
    await entry.runtime_data.coordinator.async_refresh()
    await entry.runtime_data.reconciliation.async_refresh()


async def _get_charges(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call)
    data = entry.runtime_data.coordinator.data
    start, end = _range(call)
    vin = call.data.get(ATTR_VIN)
    category = call.data.get(ATTR_CATEGORY)
    charges = []
    for charge in sorted(data.charges.values(), key=lambda c: c.start):
        if not _inside(charge.start, start, end):
            continue
        payload = charge_payload(charge, data)
        if vin and payload.get("vin") != vin:
            continue
        if category and payload.get("category") != category:
            continue
        charges.append(payload)
    response: dict[str, Any] = {
        "count": len(charges),
        "energy_kwh": round(sum(c["kwh_billed"] or 0 for c in charges), 3),
        "cost": round(sum(c["cost"] or 0 for c in charges), 2),
        "charges": charges,
    }
    return response


async def _get_reconciliation(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call)
    data = entry.runtime_data.coordinator.data
    result = entry.runtime_data.reconciliation.data
    if result is None:
        return {"charges": [], "not_reimbursed": [], "vehicle_charges": [], "sessions": [], "months": {}}
    start, end = _range(call)
    vin = call.data.get(ATTR_VIN)
    vehicle_ids = {v.id for v in data.vehicles.values() if vin is None or v.vin == vin}
    vins = {v.id: v.vin for v in data.vehicles.values()}

    def tag(payload: dict[str, Any], vehicle_id: str | None) -> dict[str, Any]:
        payload["vin"] = vins.get(vehicle_id or "")
        return payload

    charges = [
        tag(match_payload(m), m.vehicle_id)
        for m in result.charges
        if m.vehicle_id in vehicle_ids and _inside(m.start, start, end)
    ]
    unreimbursed = [
        tag(match_payload(u), u.vehicle_id)
        for u in result.unreimbursed
        if u.vehicle_id in vehicle_ids and _inside(u.start, start, end)
    ]
    reported = [
        tag(jsonable(asdict(v)), v.vehicle_id)
        for v in result.vehicle_charges
        if v.vehicle_id in vehicle_ids and _inside(v.start, start, end)
    ]
    sessions = [
        tag(jsonable(asdict(s)), s.vehicle_id)
        for s in result.sessions
        if (vin is None or s.vehicle_id in vehicle_ids) and _inside(s.start, start, end)
    ]
    first = month_key(start) if start else None
    last = month_key(end) if end else None
    months: dict[str, Any] = {}
    for vehicle_id, by_month in result.vehicle_months.items():
        if vehicle_id not in vehicle_ids:
            continue
        months[vins.get(vehicle_id, vehicle_id)] = {
            key: jsonable(asdict(summary))
            for key, summary in sorted(by_month.items())
            if (first is None or key >= first) and (last is None or key <= last)
        }
    response: dict[str, Any] = {
        "charges": charges,
        "not_reimbursed": unreimbursed,
        "vehicle_charges": reported,
        "sessions": sessions,
        "months": months,
    }
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(DOMAIN, SERVICE_REFRESH, _refresh, schema=REFRESH_SCHEMA)
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_CHARGES,
        _get_charges,
        schema=GET_CHARGES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_RECONCILIATION,
        _get_reconciliation,
        schema=GET_RECONCILIATION_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
