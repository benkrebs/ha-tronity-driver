"""Synthetic, anonymised dashboard payload for the README screenshots.

Produces the same structure as the ``tronity_driver/dashboard`` websocket command for one year of
made-up charges (Shelly plug until March, then a wallbox; charging at work and on the road; a few
deviations, unreimbursed sessions and charges missing in TRONITY).

    python scripts/screenshots/demo_data.py > scripts/screenshots/demo.json
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
START = datetime(2025, 12, 1, tzinfo=UTC)
TARIFF = 0.30
PRICE = 0.27  # own electricity price (actual cost)
BATTERY = 64.0
THRESHOLD = 10.0
VIN = "WVWZZZ00000000001"
WALLBOX_FROM = datetime(2026, 4, 1, tzinfo=UTC)

rnd = random.Random(7)


def _id() -> str:
    return "".join(rnd.choice("0123456789abcdef") for _ in range(24))


def _r(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def _month(ts: datetime) -> str:
    return f"{ts.year:04d}-{ts.month:02d}"


def _charge(start: datetime, place: str, kw: float, soc: tuple[int, int]) -> dict[str, Any]:
    battery = BATTERY * (soc[1] - soc[0]) / 100
    hours = battery / kw * 1.05
    end = start + timedelta(hours=hours)
    home = place == "home"
    billed = battery * rnd.uniform(1.15, 1.22) if home else battery * rnd.uniform(1.04, 1.1)
    return {
        "place": place,
        "billing_missing": False,
        "id": _id(),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "category": "home" if home else ("public" if place == "other" else "unassigned"),
        "location": {
            "home": "Sample Street 1, 12345 Sampletown",
            "work": "Office Park 3, 12345 Sampletown",
            "other": "Motorway services A9",
        }[place],
        "soc_start": soc[0],
        "soc_end": soc[1],
        "kwh": _r(billed),
        "battery_kwh": _r(battery),
        "cost": _r(billed * TARIFF, 2) if home else None,
        "ac": place != "other",
        "duration_h": _r(hours, 2),
        "avg_kw": _r(kw, 2),
        "max_kw": _r(kw * 1.05, 2),
        "measured_kw": None,
        "power_kw": _r(kw, 2),
        "power_source": "tronity",
        "charge_point": None,
        "status": None,
        "measured_kwh": None,
        "deviation_kwh": None,
        "deviation_percent": None,
        "deviation_cost": None,
        "diagnosis": None,
    }


def build() -> dict[str, Any]:
    charges: list[dict[str, Any]] = []
    unreimbursed: list[dict[str, Any]] = []
    reported: list[dict[str, Any]] = []
    day = START
    while day < NOW - timedelta(hours=10):
        weekday = day.weekday()
        if weekday in (0, 3) or (weekday == 5 and rnd.random() < 0.5):
            wallbox = day >= WALLBOX_FROM
            kw = rnd.uniform(10.2, 10.9) if wallbox else rnd.uniform(2.1, 2.3)
            start = day.replace(hour=rnd.choice([17, 18, 19, 20]), minute=rnd.randint(0, 59))
            low = rnd.randint(30, 55)
            charge = _charge(start, "home", kw, (low, rnd.choice([80, 80, 90])))
            measured = charge["battery_kwh"] * (
                rnd.uniform(1.08, 1.13) if wallbox else rnd.uniform(1.12, 1.18)
            )
            if rnd.random() < 0.12:  # TRONITY bills clearly less than measured
                charge["kwh"] = _r(measured * rnd.uniform(0.84, 0.9))
                charge["cost"] = _r(charge["kwh"] * TARIFF, 2)
            cp = "wallbox" if wallbox else "shelly"
            charge["charge_point"] = cp
            charge["measured_kw"] = _r(measured / charge["duration_h"], 2)
            charge["power_kw"] = charge["measured_kw"]
            charge["power_source"] = "meter"
            delta = charge["kwh"] - measured
            charge["measured_kwh"] = _r(measured)
            charge["deviation_kwh"] = _r(delta)
            charge["deviation_percent"] = _r(delta / measured * 100, 2)
            charge["deviation_cost"] = _r(delta * TARIFF, 2)
            charge["status"] = "ok" if abs(charge["deviation_percent"]) < THRESHOLD else "deviation"
            if rnd.random() < 0.04:  # meter offline
                for key in ("measured_kwh", "deviation_kwh", "deviation_percent", "deviation_cost"):
                    charge[key] = None
                charge["status"] = "tronity_only"
                end = datetime.fromisoformat(charge["end"])
                charge["diagnosis"] = {
                    "window_start": (start - timedelta(minutes=10)).isoformat(),
                    "window_end": (end + timedelta(minutes=10)).isoformat(),
                    "sessions": [
                        {
                            "charge_point": cp,
                            "start": (start + timedelta(minutes=3)).isoformat(),
                            "end": (end - timedelta(minutes=30)).isoformat(),
                            "kwh": _r(measured),
                            "vehicle": None,
                            "vehicle_name": None,
                            "reason": "away",
                            "in_window": True,
                        }
                    ],
                    "coverage_gaps": [],
                }
                charge["measured_kw"] = None
                charge["power_source"] = "tronity"
                charge["charge_point"] = None
            charges.append(charge)
        if weekday in (1, 2, 4) and rnd.random() < 0.6:
            start = day.replace(hour=7, minute=rnd.randint(30, 59))
            charges.append(_charge(start, "work", 11.0, (rnd.randint(30, 60), rnd.choice([80, 90, 100]))))
        if rnd.random() < 0.05:
            start = day.replace(hour=rnd.randint(10, 16), minute=rnd.randint(0, 59))
            charges.append(_charge(start, "other", rnd.uniform(70, 120), (rnd.randint(10, 25), 80)))
        if rnd.random() < 0.02:  # measured at home, no TRONITY charge
            start = day.replace(hour=21, minute=rnd.randint(0, 59))
            kwh = rnd.uniform(6, 14)
            cp = "wallbox" if day >= WALLBOX_FROM else "shelly"
            hours = kwh / (10.5 if cp == "wallbox" else 2.2)
            unreimbursed.append(
                {
                    "session_id": f"{cp}:{start.isoformat()}",
                    "charge_point_id": cp,
                    "start": start.isoformat(),
                    "end": (start + timedelta(hours=hours)).isoformat(),
                    "kwh": _r(kwh),
                    "status": "not_reimbursed",
                    "cost": _r(kwh * TARIFF, 2),
                    "hint": None,
                    "tronity_charge_id": None,
                    "evidence": ["charging", "soc"],
                    "soc_delta": round(kwh / BATTERY * 100),
                    "vin": VIN,
                    "tronity_pending": False,
                    "charge_point": cp,
                    "place": "home",
                    "power_kw": _r(kwh / hours, 2),
                }
            )
        if (
            day >= datetime(2026, 6, 1, tzinfo=UTC) and rnd.random() < 0.015
        ):  # car charged, TRONITY has nothing
            start = day.replace(hour=13, minute=rnd.randint(0, 59))
            soc = (rnd.randint(20, 40), rnd.choice([70, 80]))
            kwh = BATTERY * (soc[1] - soc[0]) / 100
            reported.append(
                {
                    "id": _id(),
                    "vin": VIN,
                    "start": start.isoformat(),
                    "end": (start + timedelta(hours=kwh / 11)).isoformat(),
                    "source": "charging",
                    "soc_start": soc[0],
                    "soc_end": soc[1],
                    "kwh": _r(kwh),
                    "place": "work",
                    "status": "missing",
                    "charge_point": None,
                    "tronity_pending": False,
                    "power_kw": 11.0,
                }
            )
        day += timedelta(days=1)
    _examples(unreimbursed, reported)

    synced = NOW - timedelta(hours=3)

    months = _months(charges, unreimbursed, reported)
    last = next(c for c in reversed(charges) if c["category"] == "home")
    current = _month(NOW)
    previous = _month(NOW.replace(day=1) - timedelta(days=1))
    totals = _totals(months)
    return {
        "vehicle": {
            "vin": VIN,
            "name": "Company car",
            "manufacturer": None,
            "model": "EV",
            "fleet": "Example Fleet",
            "battery_kwh": BATTERY,
            "last_sync": synced.isoformat(),
            "in_portal": True,
            "reconciled": True,
        },
        "currency": "EUR",
        "deviation_threshold": THRESHOLD,
        "tariff": TARIFF,
        "contract_start": START.date().isoformat(),
        "state": "ok",
        "live": {"charging": False},
        "state_item": {"type": "charge", **{k: last[k] for k in ("id", "start", "end")}},
        "current_month": next(m for m in months if m["month"] == current),
        "previous_month": next(m for m in months if m["month"] == previous),
        "months": months,
        "totals": totals,
        "charges": sorted(charges, key=lambda c: c["start"], reverse=True),
        "not_reimbursed": sorted(unreimbursed, key=lambda u: u["start"], reverse=True),
        "vehicle_charges": sorted(reported, key=lambda r: r["start"], reverse=True),
        "vehicle_detection": {"enabled": True, "since": START.isoformat(), "matched": len(charges)},
        "charge_points": [
            {"id": "wallbox", "title": "Wallbox", "place": "home", "archived": False},
            {"id": "shelly", "title": "Shelly plug", "place": "home", "archived": True},
        ],
        "zones": [{"id": "work", "name": "Work", "icon": "mdi:briefcase"}],
        "tronity_synced_until": synced.isoformat(),
        "updated": NOW.isoformat(),
    }


def _examples(unreimbursed: list[dict[str, Any]], reported: list[dict[str, Any]]) -> None:
    """One open item of each kind in the current month, so the screenshots show them."""
    start = datetime(2026, 11, 20, 20, 15, tzinfo=UTC)
    unreimbursed.append(
        {
            "session_id": f"wallbox:{start.isoformat()}",
            "charge_point_id": "wallbox",
            "start": start.isoformat(),
            "end": (start + timedelta(hours=1.2)).isoformat(),
            "kwh": 12.6,
            "status": "not_reimbursed",
            "cost": 3.78,
            "hint": None,
            "tronity_charge_id": None,
            "evidence": ["charging", "soc"],
            "soc_delta": 18,
            "vin": VIN,
            "tronity_pending": False,
            "charge_point": "wallbox",
            "place": "home",
            "power_kw": 10.5,
        }
    )
    start = datetime(2026, 11, 26, 7, 40, tzinfo=UTC)
    reported.append(
        {
            "id": _id(),
            "vin": VIN,
            "start": start.isoformat(),
            "end": (start + timedelta(hours=2.1)).isoformat(),
            "source": "charging",
            "soc_start": 42,
            "soc_end": 80,
            "kwh": 24.3,
            "place": "work",
            "status": "missing",
            "charge_point": None,
            "tronity_pending": False,
            "power_kw": 11.0,
        }
    )


def _months(
    charges: list[dict[str, Any]], unreimbursed: list[dict[str, Any]], reported: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    acc: dict[str, dict[str, Any]] = defaultdict(lambda: defaultdict(float))
    for c in charges:
        a = acc[c["start"][:7]]
        a["charges"] += 1
        a["energy_kwh"] += c["kwh"]
        a["hours"] += c["duration_h"]
        if c["category"] != "home":
            continue
        a["home_charges"] += 1
        a["home_kwh"] += c["kwh"]
        a["refund"] += c["cost"] or 0
        a["home_battery_kwh"] += c["battery_kwh"]
        a["home_billed_with_battery_kwh"] += c["kwh"]
        a.setdefault("status_counts", defaultdict(int))[c["status"]] += 1
        if c["status"] in ("ok", "deviation"):
            a["matched_battery_kwh"] += c["battery_kwh"]
            a["matched_tronity_kwh"] += c["kwh"]
            a["matched_measured_kwh"] += c["measured_kwh"]
            a["measured_kwh"] += c["measured_kwh"]
            a["measured_sessions"] += 1
    for u in unreimbursed:
        a = acc[u["start"][:7]]
        a["not_reimbursed_count"] += 1
        a["not_reimbursed_kwh"] += u["kwh"]
        a["not_reimbursed_cost"] += u["cost"]
        a["measured_kwh"] += u["kwh"]
        a["measured_sessions"] += 1
        a.setdefault("status_counts", defaultdict(int))["not_reimbursed"] += 1
    for r in reported:
        a = acc[r["start"][:7]]
        a["tronity_missing_count"] += 1
        a["tronity_missing_kwh"] += r["kwh"]

    rows = []
    cursor = START
    while cursor <= NOW:
        key = _month(cursor)
        a = acc[key]
        deviation = a["matched_tronity_kwh"] - a["matched_measured_kwh"]
        actual = a["measured_kwh"] * PRICE
        rows.append(
            {
                "month": key,
                "charges": int(a["charges"]),
                "home_charges": int(a["home_charges"]),
                "energy_kwh": _r(a["energy_kwh"]),
                "home_kwh": _r(a["home_kwh"]),
                "refund": _r(a["refund"], 2),
                "hours": _r(a["hours"], 1),
                "matched_battery_kwh": _r(a["matched_battery_kwh"]),
                "loss_percent": _r((a["home_billed_with_battery_kwh"] / a["home_battery_kwh"] - 1) * 100, 1)
                if a["home_battery_kwh"]
                else None,
                "home_battery_kwh": _r(a["home_battery_kwh"]),
                "home_billed_with_battery_kwh": _r(a["home_billed_with_battery_kwh"]),
                "measured_loss_percent": _r(
                    (a["matched_measured_kwh"] / a["matched_battery_kwh"] - 1) * 100, 1
                )
                if a["matched_battery_kwh"]
                else None,
                "other_vehicles_kwh": _r(rnd.choice([0.0, 0.0, 3.2, 7.5])),
                "measured_kwh": _r(a["measured_kwh"]),
                "measured_sessions": int(a["measured_sessions"]),
                "matched_tronity_kwh": _r(a["matched_tronity_kwh"]),
                "matched_measured_kwh": _r(a["matched_measured_kwh"]),
                "deviation_kwh": _r(deviation),
                "deviation_percent": _r(deviation / a["matched_measured_kwh"] * 100, 2)
                if a["matched_measured_kwh"]
                else None,
                "deviation_cost": _r(deviation * TARIFF, 2),
                "not_reimbursed_count": int(a["not_reimbursed_count"]),
                "not_reimbursed_kwh": _r(a["not_reimbursed_kwh"]),
                "not_reimbursed_cost": _r(a["not_reimbursed_cost"], 2),
                "tronity_missing_count": int(a["tronity_missing_count"]),
                "tronity_missing_kwh": _r(a["tronity_missing_kwh"]),
                "actual_cost": _r(actual, 2),
                "balance": _r(a["refund"] - actual, 2),
                "status_counts": dict(a.get("status_counts", {})),
            }
        )
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    return rows


def _totals(months: list[dict[str, Any]]) -> dict[str, Any]:
    def s(field: str) -> float:
        return sum(m[field] or 0 for m in months)

    return {
        "refund": _r(s("refund"), 2),
        "home_kwh": _r(s("home_kwh")),
        "energy_kwh": _r(s("energy_kwh")),
        "home_charges": int(s("home_charges")),
        "charges": int(s("charges")),
        "measured_kwh": _r(s("measured_kwh")),
        "deviation_kwh": _r(s("deviation_kwh")),
        "deviation_cost": _r(s("deviation_cost"), 2),
        "deviation_percent": _r(s("deviation_kwh") / s("matched_measured_kwh") * 100, 2),
        "not_reimbursed_kwh": _r(s("not_reimbursed_kwh")),
        "not_reimbursed_cost": _r(s("not_reimbursed_cost"), 2),
        "since": months[0]["month"],
    }


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
