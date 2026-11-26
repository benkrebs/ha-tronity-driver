"""Diagnostics download."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_INITIAL_SID
from .data import TronityConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_INITIAL_SID,
    "sid",
    "email",
    "firstName",
    "lastName",
    "phone",
    "iban",
    "bic",
    "paymentRecipient",
    "privateKey",
    "referralId",
    "address",
    "addressLocation",
    "location",
    "latitude",
    "longitude",
    "line1",
    "userId",
    "vin",
    "licensePlate",
    "odometer",
    "device_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TronityConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics."""
    runtime = entry.runtime_data
    data = runtime.coordinator.data
    result = runtime.reconciliation.data
    return {
        "entry": async_redact_data({"data": dict(entry.data), "options": dict(entry.options)}, TO_REDACT),
        "subentries": [
            {"type": s.subentry_type, "data": async_redact_data(dict(s.data), TO_REDACT)}
            for s in entry.subentries.values()
        ],
        "portal": None
        if data is None
        else async_redact_data(
            {
                "user": dict(data.user.raw),
                "vehicles": [dict(v.raw) for v in data.vehicles.values()],
                "cards": [dict(c.raw) for c in data.cards.values()],
                "charges_count": len(data.charges),
                "recent_charges": [
                    dict(c.raw) for c in sorted(data.charges.values(), key=lambda c: c.start)[-5:]
                ],
                "month_stats": {
                    vid: {k: dict(m.raw) for k, m in months.items()}
                    for vid, months in data.month_stats.items()
                },
            },
            TO_REDACT,
        ),
        "reconciliation": {
            "coverage": {
                cp: {"start": c.start.isoformat(), "end": c.end.isoformat()}
                for cp, c in runtime.reconciliation.coverage.items()
            },
            "quality": runtime.reconciliation.quality,
            "sessions": len(runtime.reconciliation.sessions),
            "result": result.as_dict() if result else None,
        },
        "live": {
            cp: {
                "charging": t.charging,
                "vehicle_id": t.vehicle_id,
                "session_kwh": t.session.kwh if t.session else None,
            }
            for cp, t in runtime.trackers.items()
        },
    }
