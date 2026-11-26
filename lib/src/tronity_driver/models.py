"""Typed models for the TRONITY Driver API.

Parsing is tolerant: unknown fields are ignored, missing optional fields become ``None``.
Every model keeps the original payload in ``raw`` so callers can persist and re-parse it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any


class ChargeCategory(StrEnum):
    """Category of a charge, derived from the assigned charging rate ("card")."""

    HOME = "home"
    COMPANY = "company"
    PUBLIC = "public"
    PRIVATE = "private"
    SUPERCHARGER = "supercharger"
    UNASSIGNED = "unassigned"


_CARD_CATEGORY = {
    "home": ChargeCategory.HOME,
    "company": ChargeCategory.COMPANY,
    "public": ChargeCategory.PUBLIC,
    "private": ChargeCategory.PRIVATE,
    "supercharger": ChargeCategory.SUPERCHARGER,
}


def _float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    number = _float(value)
    return None if number is None else round(number)


def _bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) and value != "" else None


def _ms(value: Any) -> datetime | None:
    number = _float(value)
    if number is None:
        return None
    return datetime.fromtimestamp(number / 1000, tz=UTC)


def _iso(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _point(value: Any) -> tuple[float | None, float | None]:
    """Return (latitude, longitude) from a GeoJSON point."""
    if isinstance(value, Mapping):
        coords = value.get("coordinates")
        if isinstance(coords, list | tuple) and len(coords) >= 2:
            return _float(coords[1]), _float(coords[0])
    return None, None


@dataclass(frozen=True, slots=True)
class Address:
    """Postal address of a charge location (as geocoded by TRONITY)."""

    line1: str | None = None
    postcode: str | None = None
    city: str | None = None
    country: str | None = None

    @classmethod
    def from_api(cls, value: Any) -> Address | None:
        """Parse the JSON string (or object) TRONITY stores in ``charge.address``."""
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return cls(line1=value) if value else None
        if not isinstance(value, Mapping):
            return None
        return cls(
            line1=_str(value.get("line1")),
            postcode=_str(value.get("postcode")),
            city=_str(value.get("city")),
            country=_str(value.get("country")),
        )

    def __str__(self) -> str:
        city = " ".join(part for part in (self.postcode, self.city) if part)
        return ", ".join(part for part in (self.line1, city) if part)


@dataclass(frozen=True, slots=True)
class User:
    """The logged-in portal user."""

    id: str
    email: str | None
    first_name: str | None
    last_name: str | None
    language: str | None
    currency: str
    distance_unit: str | None
    fleet_id: str | None
    partner: str | None
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> User:
        """Parse ``GET /v1/users/me``."""
        return cls(
            id=str(data["id"]),
            email=_str(data.get("email")),
            first_name=_str(data.get("firstName")),
            last_name=_str(data.get("lastName")),
            language=_str(data.get("language")),
            currency=_str(data.get("currency")) or "EUR",
            distance_unit=_str(data.get("unit")),
            fleet_id=_str(data.get("fleetId")),
            partner=_str(data.get("partner")),
            raw=data,
        )

    @property
    def name(self) -> str | None:
        """Full name."""
        name = " ".join(part for part in (self.first_name, self.last_name) if part)
        return name or None


@dataclass(frozen=True, slots=True)
class Driver:
    """Driver profile within the fleet."""

    id: str
    payment_recipient: str | None
    fleet_id: str | None
    partner: str | None
    currency: str
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Driver:
        """Parse ``GET /v1/drivers``."""
        return cls(
            id=str(data.get("id", "")),
            payment_recipient=_str(data.get("paymentRecipient")),
            fleet_id=_str(data.get("fleetId")),
            partner=_str(data.get("partner")),
            currency=_str(data.get("currency")) or "EUR",
            raw=data,
        )


@dataclass(frozen=True, slots=True)
class Vehicle:
    """A vehicle registered in the portal."""

    id: str
    vin: str
    display_name: str | None
    manufacturer: str | None
    model: str | None
    battery_kwh: float | None
    fleet_id: str | None
    fleet_name: str | None
    use_tcu: bool
    offline: bool
    paused: bool
    archived: bool
    license_plate: str | None
    last_sync_at: datetime | None
    created_at: datetime | None
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Vehicle:
        """Parse an element of ``GET /v1/vehicles``."""
        return cls(
            id=str(data["id"]),
            vin=str(data.get("vin") or data["id"]),
            display_name=_str(data.get("displayName")),
            manufacturer=_str(data.get("manufacture")),
            model=_str(data.get("model")),
            battery_kwh=_float(data.get("kWh")),
            fleet_id=_str(data.get("fleetId")),
            fleet_name=_str(data.get("fleetName")),
            use_tcu=bool(data.get("useTCU")),
            offline=bool(data.get("offline")),
            paused=bool(data.get("pause")),
            archived=bool(data.get("archive")),
            license_plate=_str(data.get("licensePlate")),
            last_sync_at=_iso(data.get("lastSyncAt")),
            created_at=_iso(data.get("createdAt")),
            raw=data,
        )

    @property
    def name(self) -> str:
        """Human readable name."""
        return self.display_name or self.model or self.vin


@dataclass(frozen=True, slots=True)
class CardPrice:
    """One price row of a charging rate."""

    ac: bool | None
    price: float
    unit: str
    country: str | None


@dataclass(frozen=True, slots=True)
class Card:
    """A charging rate ("Ladetarif"), e.g. the home charging rate used for reimbursement."""

    id: str
    name: str
    category: ChargeCategory
    currency: str
    prices: tuple[CardPrice, ...]
    base: float
    flat: float
    active: bool
    start_date: datetime | None
    end_date: datetime | None
    address: str | None
    latitude: float | None
    longitude: float | None
    radius: float | None
    vehicle_id: str | None
    fleet: bool
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Card:
        """Parse an element of ``GET /v1/cards``."""
        prices = []
        for row in data.get("prices") or []:
            if isinstance(row, Mapping) and (price := _float(row.get("price"))) is not None:
                prices.append(
                    CardPrice(
                        ac=_bool(row.get("ac")),
                        price=price,
                        unit=_str(row.get("unit")) or "kWh",
                        country=_str(row.get("country")),
                    )
                )
        latitude, longitude = _point(data.get("addressLocation"))
        category = str(data.get("category") or "").lower()
        return cls(
            id=str(data["id"]),
            name=_str(data.get("name")) or str(data["id"]),
            category=_CARD_CATEGORY.get(category, ChargeCategory.UNASSIGNED),
            currency=_str(data.get("currency")) or "EUR",
            prices=tuple(prices),
            base=_float(data.get("base")) or 0.0,
            flat=_float(data.get("flat")) or 0.0,
            active=bool(data.get("active", True)),
            start_date=_iso(data.get("startDate")),
            end_date=_iso(data.get("endDate")),
            address=_str(data.get("address")),
            latitude=latitude,
            longitude=longitude,
            radius=_float(data.get("radius")),
            vehicle_id=_str(data.get("vehicleId")),
            fleet=bool(data.get("fleet")),
            raw=data,
        )

    def price_per_kwh(self, ac: bool | None = True) -> float | None:
        """Energy price for AC or DC charging."""
        kwh_prices = [p for p in self.prices if p.unit.lower() == "kwh"]
        for price in kwh_prices:
            if price.ac is ac:
                return price.price
        return kwh_prices[0].price if kwh_prices else None

    def is_valid_at(self, when: datetime) -> bool:
        """Return whether the rate is active and valid at ``when``."""
        if not self.active:
            return False
        if self.start_date and when < self.start_date:
            return False
        return not (self.end_date and when > self.end_date)


@dataclass(frozen=True, slots=True)
class Charge:
    """A charging session recorded by TRONITY."""

    id: str
    vehicle_id: str
    start: datetime
    end: datetime
    start_level: int | None
    end_level: int | None
    kwh: float | None
    """Energy that went into the battery (OEM data)."""
    kwh_bill: float | None
    """Estimated grid-side energy including losses."""
    kwh_final: float | None
    """Energy that is billed/reimbursed."""
    kwh_tcu: bool | None
    kwh_oem: bool | None
    battery_kwh: float | None
    avg_kw: float | None
    max_kw: float | None
    ac: bool | None
    cost: float | None
    card_id: str | None
    latitude: float | None
    longitude: float | None
    address: Address | None
    odometer: float | None
    outside_temperature: float | None
    comment: str | None
    manually: bool
    changed: bool
    locked: bool
    rules_valid: bool | None
    created_at: datetime | None
    updated_at: datetime | None
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Charge:
        """Parse an element of ``GET /v1/charges``."""
        start = _ms(data.get("startTime"))
        end = _ms(data.get("endTime")) or start
        if start is None or end is None:
            raise ValueError(f"charge {data.get('id')} has no start time")
        latitude = _float(data.get("latitude"))
        longitude = _float(data.get("longitude"))
        if latitude is None or longitude is None:
            latitude, longitude = _point(data.get("location"))
        return cls(
            id=str(data["id"]),
            vehicle_id=str(data.get("vehicleId") or ""),
            start=start,
            end=max(start, end),
            start_level=_int(data.get("startLevel")),
            end_level=_int(data.get("endLevel")),
            kwh=_float(data.get("kWh")),
            kwh_bill=_float(data.get("kWhBill")),
            kwh_final=_float(data.get("kWhFinal")),
            kwh_tcu=_bool(data.get("kWhTCU")),
            kwh_oem=_bool(data.get("kWhOEM")),
            battery_kwh=_float(data.get("batterykWh")),
            avg_kw=_float(data.get("avgkW")),
            max_kw=_float(data.get("max")),
            ac=_bool(data.get("ac")),
            cost=_float(data.get("cost")),
            card_id=_str(data.get("cardId")),
            latitude=latitude,
            longitude=longitude,
            address=Address.from_api(data.get("address")),
            odometer=_float(data.get("odometer")),
            outside_temperature=_float(data.get("outTemp")),
            comment=_str(data.get("comment")),
            manually=bool(data.get("manually")),
            changed=bool(data.get("changed")),
            locked=bool(data.get("locked")),
            rules_valid=_bool(data.get("rulesValid")),
            created_at=_iso(data.get("createdAt")),
            updated_at=_iso(data.get("updatedAt")),
            raw=data,
        )

    @property
    def energy_kwh(self) -> float:
        """Billed energy as shown by the portal (``kWhFinal ?? kWhBill ?? kWh``)."""
        for value in (self.kwh_final, self.kwh_bill, self.kwh):
            if value is not None:
                return value
        return 0.0

    @property
    def duration(self) -> timedelta:
        """Charging duration."""
        return self.end - self.start

    @property
    def loss_factor(self) -> float | None:
        """Billed energy divided by battery energy (1.2 = 20 % surcharge)."""
        if not self.kwh or self.kwh <= 0 or self.energy_kwh <= 0:
            return None
        return self.energy_kwh / self.kwh

    @property
    def price_per_kwh(self) -> float | None:
        """Effective reimbursement price derived from cost and billed energy."""
        if self.cost is None or self.energy_kwh <= 0:
            return None
        return self.cost / self.energy_kwh

    def category(self, cards: Mapping[str, Card]) -> ChargeCategory:
        """Category of this charge, resolved through its charging rate."""
        if self.card_id and (card := cards.get(self.card_id)):
            return card.category
        return ChargeCategory.UNASSIGNED

    def is_home(self, cards: Mapping[str, Card]) -> bool:
        """Whether the charge counts as a reimbursable home charge."""
        return self.category(cards) is ChargeCategory.HOME


@dataclass(frozen=True, slots=True)
class PortalAddress:
    """An address stored in the driver's profile (e.g. home)."""

    id: str
    address: str | None
    country: str | None
    latitude: float | None
    longitude: float | None
    archived: bool

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> PortalAddress:
        """Parse an element of ``GET /v1/addresses``."""
        latitude, longitude = _point(data.get("location"))
        return cls(
            id=str(data["id"]),
            address=_str(data.get("address")),
            country=_str(data.get("countryIso")),
            latitude=latitude,
            longitude=longitude,
            archived=bool(data.get("archived")),
        )


@dataclass(frozen=True, slots=True)
class Stats:
    """Aggregated statistics of a vehicle over a period."""

    kwh: float
    cost: float
    home_cost: float
    total: int
    total_home: int
    total_company: int
    total_public: int
    ac_kwh: float
    dc_kwh: float
    duration: timedelta
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Stats:
        """Parse ``POST /v1/charges/stats``."""
        return cls(
            kwh=_float(data.get("kWh")) or 0.0,
            cost=_float(data.get("cost")) or 0.0,
            home_cost=_float(data.get("homeCost")) or 0.0,
            total=_int(data.get("total")) or 0,
            total_home=_int(data.get("totalHome")) or 0,
            total_company=_int(data.get("totalCompany")) or 0,
            total_public=_int(data.get("totalPublic")) or 0,
            ac_kwh=max(_float(data.get("ac")) or 0.0, 0.0),
            dc_kwh=max(_float(data.get("dc")) or 0.0, 0.0),
            duration=timedelta(milliseconds=_float(data.get("duration")) or 0.0),
            raw=data,
        )


@dataclass(frozen=True, slots=True)
class MonthStats:
    """Statistics of one calendar month."""

    year: int
    month: int
    kwh: float
    home_kwh: float
    cost: float
    home_cost: float
    total: int
    total_home: int
    total_company: int
    total_public: int
    duration: timedelta
    charges_per_day: tuple[int, ...]
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> MonthStats:
        """Parse an element of ``POST /v1/charges/stats-month``."""
        yearmonth = str(data.get("yearmonth", "000000"))
        return cls(
            year=int(yearmonth[:4]),
            month=int(yearmonth[4:6]),
            kwh=_float(data.get("kWh")) or 0.0,
            home_kwh=_float(data.get("homeKWh")) or 0.0,
            cost=_float(data.get("cost")) or 0.0,
            home_cost=_float(data.get("homeCost")) or 0.0,
            total=_int(data.get("total")) or 0,
            total_home=_int(data.get("totalHome")) or 0,
            total_company=_int(data.get("totalCompany")) or 0,
            total_public=_int(data.get("totalPublic")) or 0,
            duration=timedelta(milliseconds=_float(data.get("duration")) or 0.0),
            charges_per_day=tuple(_int(d) or 0 for d in data.get("days") or []),
            raw=data,
        )


@dataclass(frozen=True, slots=True)
class YearStats:
    """Statistics of one calendar year."""

    year: int
    kwh: float
    cost: float
    total: int
    total_home: int
    total_company: int
    total_public: int
    raw: Mapping[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> YearStats:
        """Parse an element of ``POST /v1/charges/stats-year``."""
        return cls(
            year=int(str(data.get("year", "0"))),
            kwh=_float(data.get("kWh")) or 0.0,
            cost=_float(data.get("cost")) or 0.0,
            total=_int(data.get("total")) or 0,
            total_home=_int(data.get("totalHome")) or 0,
            total_company=_int(data.get("totalCompany")) or 0,
            total_public=_int(data.get("totalPublic")) or 0,
            raw=data,
        )
