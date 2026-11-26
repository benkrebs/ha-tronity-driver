"""Long-term archive of reconciliation results.

Everything the reconciliation computed is copied into the store and never deleted, so deviations,
refunds and unreimbursed energy stay available when a charge point is replaced, a vehicle mapping is
removed or a vehicle leaves TRONITY.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

from .api.reconcile import ReconcileResult, jsonable
from .data import TronityData, TronityStore
from .events import match_payload


def archive(store: TronityStore) -> dict[str, Any]:
    """The archive section of the store."""
    data: dict[str, Any] = store.data.setdefault("archive", {})
    data.setdefault("charges", {})
    data.setdefault("unreimbursed", {})
    data.setdefault("months", {})
    return data


def update_archive(store: TronityStore, data: TronityData, result: ReconcileResult) -> bool:
    """Merge a reconciliation result into the archive. Returns whether something changed."""
    target = archive(store)
    before = hashlib.sha1(json.dumps(target, sort_keys=True).encode()).hexdigest()
    vins = {v.id: v.vin for v in data.vehicles.values()}

    for match in result.charges:
        target["charges"][match.charge_id] = {**match_payload(match), "vin": vins.get(match.vehicle_id)}

    # sessions reconciled again replace their previous verdict (e.g. TRONITY delivered the charge late)
    reconciled = {s.session_id for s in result.sessions}
    open_items = {u.session_id for u in result.unreimbursed}
    for session_id in list(target["unreimbursed"]):
        if session_id in reconciled and session_id not in open_items:
            del target["unreimbursed"][session_id]
    for item in result.unreimbursed:
        target["unreimbursed"][item.session_id] = {**match_payload(item), "vin": vins.get(item.vehicle_id)}

    for vehicle_id, months in result.vehicle_months.items():
        vin = vins.get(vehicle_id)
        if vin is None:
            continue
        by_month = target["months"].setdefault(vin, {})
        for key, summary in months.items():
            by_month[key] = jsonable(asdict(summary))

    after = hashlib.sha1(json.dumps(target, sort_keys=True).encode()).hexdigest()
    if after != before:
        store.save()
        return True
    return False
