"""Vehicle events (event entity + bus event) and payload helpers."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from tronity_driver import Charge
from tronity_driver.cli import charge_row
from tronity_driver.reconcile import ChargeMatch, UnreimbursedEnergy, jsonable

from .const import BUS_EVENT, signal_event
from .data import TronityConfigEntry, TronityData, TronityStore


def charge_payload(charge: Charge, data: TronityData) -> dict[str, Any]:
    """Flat, JSON-serialisable representation of a charge."""
    row = charge_row(charge, data.vehicles, data.cards)
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}


def match_payload(match: ChargeMatch | UnreimbursedEnergy) -> dict[str, Any]:
    """JSON-serialisable reconciliation item."""
    payload: dict[str, Any] = jsonable(asdict(match))
    return payload


@callback
def async_emit_event(
    hass: HomeAssistant,
    entry: TronityConfigEntry,
    store: TronityStore,
    *,
    key: str,
    vehicle_id: str,
    event_type: str,
    data: dict[str, Any],
    fire: bool = True,
) -> None:
    """Emit a vehicle event once per ``key``."""
    if store.notified(key):
        return
    store.mark_notified(key)
    if not fire:
        return
    payload = {"config_entry_id": entry.entry_id, "vehicle_id": vehicle_id, "type": event_type, **data}
    async_dispatcher_send(hass, signal_event(entry.entry_id), vehicle_id, event_type, payload)
    hass.bus.async_fire(BUS_EVENT, payload)
