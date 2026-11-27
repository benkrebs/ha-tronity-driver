"""Long-term archive of reconciliation results.

Everything the reconciliation computed is copied into the store, so deviations, refunds and
unreimbursed energy stay available when a vehicle mapping is removed or a vehicle leaves TRONITY.
For vehicles that are reconciled right now the current result is complete (the session log and the
charge cache are never pruned) and replaces their archive; entries of vehicles that are no longer
mapped are kept as they are.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import asdict
from typing import Any

from .api.reconcile import ReconcileResult, jsonable
from .data import TronityData, TronityStore
from .events import match_payload

SECTIONS = ("charges", "unreimbursed", "vehicle_charges")


def archive(store: TronityStore) -> dict[str, Any]:
    """The archive section of the store."""
    data: dict[str, Any] = store.data.setdefault("archive", {})
    for section in SECTIONS:
        data.setdefault(section, {})
    data.setdefault("months", {})
    return data


def update_archive(
    store: TronityStore, data: TronityData, result: ReconcileResult, reconciled: Iterable[str] = ()
) -> bool:
    """Merge a reconciliation result into the archive. Returns whether something changed.

    ``reconciled`` are the vehicle ids the result covers completely.
    """
    target = archive(store)
    before = hashlib.sha1(json.dumps(target, sort_keys=True).encode()).hexdigest()
    vins = {v.id: v.vin for v in data.vehicles.values()}
    current = {vin for vehicle_id in reconciled if (vin := vins.get(vehicle_id))}

    # drop what the current result no longer contains (e.g. sessions before the contract start,
    # sessions attributed differently, deleted charges)
    for section in SECTIONS:
        for key in [k for k, item in target[section].items() if item.get("vin") in current]:
            del target[section][key]
    for vin in current:
        target["months"][vin] = {}

    for match in result.charges:
        target["charges"][match.charge_id] = {**match_payload(match), "vin": vins.get(match.vehicle_id)}
    for item in result.unreimbursed:
        target["unreimbursed"][item.session_id] = {**match_payload(item), "vin": vins.get(item.vehicle_id)}
    for vcharge in result.vehicle_charges:
        target["vehicle_charges"][vcharge.id] = {
            **jsonable(asdict(vcharge)),
            "id": vcharge.id,
            "vin": vins.get(vcharge.vehicle_id),
        }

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
