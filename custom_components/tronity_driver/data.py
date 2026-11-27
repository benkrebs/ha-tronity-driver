"""Runtime data and persistence of the integration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import (
    Card,
    Charge,
    ChargeCategory,
    Driver,
    MonthStats,
    TronityClient,
    User,
    Vehicle,
    YearStats,
)
from .const import (
    CONF_CHARGE_POINTS,
    CONF_CONTRACT_START,
    CONF_VEHICLE_ID,
    DEFAULT_OPTIONS,
    DOMAIN,
    SUBENTRY_CHARGE_POINT,
    SUBENTRY_VEHICLE,
)

if TYPE_CHECKING:
    from .coordinator import TronityCoordinator
    from .live import ChargePointTracker
    from .reconciliation import ReconciliationCoordinator

STORE_VERSION = 1

type TronityConfigEntry = ConfigEntry[TronityRuntimeData]


def month_key(when: datetime) -> str:
    """``YYYY-MM`` of ``when`` in the Home Assistant time zone."""
    return dt_util.as_local(when).strftime("%Y-%m")


def month_start(when: datetime, offset: int = 0) -> datetime:
    """Start of the (offset) month of ``when`` in local time."""
    local = dt_util.as_local(when)
    year, month = local.year, local.month + offset
    while month < 1:
        year, month = year - 1, month + 12
    while month > 12:
        year, month = year + 1, month - 12
    return local.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)


@dataclass(slots=True)
class TronityData:
    """Snapshot of the portal."""

    user: User
    driver: Driver | None
    vehicles: dict[str, Vehicle]
    cards: dict[str, Card]
    charges: dict[str, Charge]
    month_stats: dict[str, dict[str, MonthStats]] = field(default_factory=dict)
    year_stats: dict[str, dict[int, YearStats]] = field(default_factory=dict)
    fetched_at: datetime = field(default_factory=dt_util.utcnow)
    retired: set[str] = field(default_factory=set)
    """Vehicles no longer in the portal (kept with their charges)."""

    def charges_of(self, vehicle_id: str) -> list[Charge]:
        """Charges of a vehicle, oldest first."""
        return sorted((c for c in self.charges.values() if c.vehicle_id == vehicle_id), key=lambda c: c.start)

    def category(self, charge: Charge) -> ChargeCategory:
        """Category of a charge."""
        return charge.category(self.cards)

    def home_card(self, vehicle_id: str, when: datetime | None = None) -> Card | None:
        """Home charging rate valid for a vehicle at ``when`` (default: now)."""
        when = when or dt_util.utcnow()
        homes = [
            c
            for c in self.cards.values()
            if c.category is ChargeCategory.HOME and c.vehicle_id in (None, vehicle_id)
        ]
        valid = [c for c in homes if c.is_valid_at(when)]
        candidates = valid or [c for c in homes if c.active] or homes
        if not candidates:
            return None
        return max(candidates, key=lambda c: c.start_date or dt_util.utc_from_timestamp(0))

    def vehicle_by_vin(self, vin: str) -> Vehicle | None:
        """Vehicle with the given VIN."""
        return next((v for v in self.vehicles.values() if v.vin == vin), None)


@dataclass(slots=True)
class TronityRuntimeData:
    """Objects living as long as the config entry is loaded."""

    client: TronityClient
    store: TronityStore
    coordinator: TronityCoordinator
    reconciliation: ReconciliationCoordinator
    trackers: dict[str, ChargePointTracker] = field(default_factory=dict)


def options(entry: ConfigEntry) -> dict[str, Any]:
    """Options with defaults."""
    return {**DEFAULT_OPTIONS, **entry.options}


def contract_start(entry: ConfigEntry, data: TronityData | None) -> datetime | None:
    """Start of the reimbursement contract: the option, else the day of the first TRONITY charge."""
    configured = entry.options.get(CONF_CONTRACT_START)
    if isinstance(configured, str) and (day := dt_util.parse_date(configured)) is not None:
        return dt_util.start_of_local_day(day)
    if data is None or not data.charges:
        return None
    first = min(charge.start for charge in data.charges.values())
    return dt_util.start_of_local_day(dt_util.as_local(first).date())


def charge_points(entry: ConfigEntry) -> dict[str, ConfigSubentry]:
    """Charge point subentries by id."""
    return {sid: sub for sid, sub in entry.subentries.items() if sub.subentry_type == SUBENTRY_CHARGE_POINT}


def vehicle_mappings(entry: ConfigEntry) -> dict[str, ConfigSubentry]:
    """Vehicle subentries by TRONITY vehicle id."""
    return {
        sub.data[CONF_VEHICLE_ID]: sub
        for sub in entry.subentries.values()
        if sub.subentry_type == SUBENTRY_VEHICLE
    }


def allowed_charge_points(entry: ConfigEntry, mapping: ConfigSubentry) -> list[str]:
    """Charge point ids a mapped vehicle may use."""
    existing = charge_points(entry)
    chosen = [cp for cp in mapping.data.get(CONF_CHARGE_POINTS) or [] if cp in existing]
    return chosen or list(existing)


class TronityStore:
    """Persistent state of one config entry (portal session, charge cache, session log)."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Initialize."""
        self._main: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}")
        self._sessions: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}.sessions")
        self.data: dict[str, Any] = {}
        self.sessions: dict[str, Any] = {}

    async def async_load(self) -> None:
        """Load both stores."""
        self.data = await self._main.async_load() or {}
        self.sessions = await self._sessions.async_load() or {}
        self.data.setdefault("charges", {})
        self.data.setdefault("notified", [])
        self.data.setdefault("last_sync", {})
        self.data.setdefault("stat_hours", {})
        self.data.setdefault("stat_hash", {})
        self.sessions.setdefault("charge_points", {})

    def save(self) -> None:
        """Schedule saving the main store."""
        self._main.async_delay_save(lambda: self.data, 5)

    def save_sessions(self) -> None:
        """Schedule saving the session log."""
        self._sessions.async_delay_save(lambda: self.sessions, 5)

    async def async_flush(self) -> None:
        """Write pending data now."""
        await self._main.async_save(self.data)
        await self._sessions.async_save(self.sessions)

    async def async_remove(self) -> None:
        """Delete the stored files."""
        await self._main.async_remove()
        await self._sessions.async_remove()

    @property
    def sid(self) -> str | None:
        """Stored portal session."""
        sid = self.data.get("sid")
        return sid if isinstance(sid, str) else None

    def set_sid(self, sid: str | None) -> None:
        """Remember a new portal session."""
        self.data["sid"] = sid
        self.save()

    def notified(self, key: str) -> bool:
        """Whether an event was already emitted."""
        return key in self.data["notified"]

    def mark_notified(self, key: str) -> None:
        """Remember an emitted event (bounded list)."""
        notified: list[str] = self.data["notified"]
        notified.append(key)
        del notified[:-2000]
        self.save()

    def charge_point_log(self, charge_point_id: str) -> dict[str, Any] | None:
        """Session log of a charge point."""
        log: dict[str, Any] | None = self.sessions["charge_points"].get(charge_point_id)
        return log

    def set_charge_point_log(self, charge_point_id: str, log: Mapping[str, Any]) -> None:
        """Replace the session log of a charge point."""
        self.sessions["charge_points"][charge_point_id] = dict(log)
        self.save_sessions()
