"""Constants of the TRONITY Driver integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Final

DOMAIN: Final = "tronity_driver"
LOGGER = logging.getLogger(__package__)

# Config entry data
CONF_PORTAL_URL: Final = "portal_url"
CONF_API_URL: Final = "api_url"
CONF_INITIAL_SID: Final = "initial_sid"
DEFAULT_PORTAL_URL: Final = "https://lim.tronity.io"

# Options
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_TRIGGER_SYNC: Final = "trigger_sync"
CONF_SYNC_INTERVAL: Final = "sync_interval"
CONF_DEVIATION_PERCENT: Final = "deviation_percent"
CONF_DEVIATION_KWH: Final = "deviation_kwh"
CONF_TOLERANCE: Final = "tolerance"
CONF_TRONITY_WAIT: Final = "tronity_wait"
CONF_MIN_POWER: Final = "min_power"
CONF_MAX_GAP: Final = "max_gap"
CONF_MIN_SESSION_KWH: Final = "min_session_kwh"
CONF_BACKFILL_DAYS: Final = "backfill_days"
CONF_CONTRACT_START: Final = "contract_start"
"""Start of the reimbursement contract (``YYYY-MM-DD``); unset: day of the first TRONITY charge."""

DEFAULT_OPTIONS: Final[dict[str, float | bool]] = {
    CONF_SCAN_INTERVAL: 30,
    CONF_TRIGGER_SYNC: True,
    CONF_SYNC_INTERVAL: 60,
    CONF_DEVIATION_PERCENT: 10,
    CONF_DEVIATION_KWH: 0.5,
    CONF_TOLERANCE: 10,
    CONF_TRONITY_WAIT: 12,
    CONF_MIN_POWER: 300,
    CONF_MAX_GAP: 20,
    CONF_MIN_SESSION_KWH: 0.5,
    CONF_BACKFILL_DAYS: 62,
}

OPTION_SECTIONS: Final[dict[str, tuple[str, ...]]] = {
    "polling": (CONF_SCAN_INTERVAL, CONF_TRIGGER_SYNC, CONF_SYNC_INTERVAL),
    "reconciliation": (CONF_DEVIATION_PERCENT, CONF_DEVIATION_KWH, CONF_TOLERANCE, CONF_TRONITY_WAIT),
    "detection": (CONF_MIN_POWER, CONF_MAX_GAP, CONF_MIN_SESSION_KWH, CONF_BACKFILL_DAYS),
}

# Subentries
SUBENTRY_CHARGE_POINT: Final = "charge_point"
SUBENTRY_VEHICLE: Final = "vehicle"

CONF_ENERGY_ENTITY: Final = "energy_entity"
CONF_POWER_ENTITY: Final = "power_entity"
CONF_ZONE: Final = "zone"
CONF_PRICE_ENTITY: Final = "price_entity"
CONF_PRICE_FIXED: Final = "price_fixed"

CONF_VEHICLE_ID: Final = "vehicle_id"
CONF_VIN: Final = "vin"
CONF_DEVICE_ID: Final = "device_id"
CONF_SOC_ENTITY: Final = "soc_entity"
CONF_LOCATION_ENTITY: Final = "location_entity"
CONF_CHARGING_ENTITY: Final = "charging_entity"
CONF_CHARGE_POINTS: Final = "charge_points"

# Behaviour
CHARGES_LOOKBACK: Final = timedelta(days=62)
FULL_FETCH_INTERVAL: Final = timedelta(hours=24)
RECONCILE_INTERVAL: Final = timedelta(minutes=10)
SESSION_RETENTION: Final = timedelta(days=400)
SYNC_STALE_AFTER: Final = timedelta(hours=24)
RECENT_EVENT_AGE: Final = timedelta(days=7)

# Reconciliation entities live on the vehicle device of the main entry (a device can only belong to
# one subentry); they are removed when the vehicle mapping is deleted.
RECON_ENTITY_KEYS: Final = frozenset(
    {
        "home_charging_state",
        "last_deviation_percent",
        "last_deviation_energy",
        "last_deviation_cost",
        "deviation_month_percent",
        "deviation_month_energy",
        "deviation_month_cost",
        "measured_home_energy_month",
        "measured_sessions_month",
        "not_reimbursed_month_count",
        "not_reimbursed_month_energy",
        "not_reimbursed_month_cost",
        "actual_cost_month",
        "refund_balance_month",
        "home_charging",
        "reconciliation_problem",
    }
)

CHARGING_STATES: Final = frozenset({"on", "true", "charging", "laden", "lädt", "charge"})

EVENT_TYPE_NEW_CHARGE: Final = "new_charge"
EVENT_TYPE_NEW_HOME_CHARGE: Final = "new_home_charge"
EVENT_TYPE_DEVIATION: Final = "deviation"
EVENT_TYPE_NOT_REIMBURSED: Final = "not_reimbursed"
EVENT_TYPE_TRONITY_ONLY: Final = "tronity_only"
EVENT_TYPES: Final = [
    EVENT_TYPE_NEW_CHARGE,
    EVENT_TYPE_NEW_HOME_CHARGE,
    EVENT_TYPE_DEVIATION,
    EVENT_TYPE_NOT_REIMBURSED,
    EVENT_TYPE_TRONITY_ONLY,
]
BUS_EVENT: Final = f"{DOMAIN}_event"


def signal_event(entry_id: str) -> str:
    """Dispatcher signal for vehicle events."""
    return f"{DOMAIN}_{entry_id}_event"
