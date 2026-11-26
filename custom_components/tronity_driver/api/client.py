"""High level client for the TRONITY Driver API."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from .auth import TronityAuth
from .exceptions import TronityApiError
from .models import (
    Card,
    Charge,
    Driver,
    MonthStats,
    PortalAddress,
    Stats,
    User,
    Vehicle,
    YearStats,
)

_LOGGER = logging.getLogger(__name__)

PAGE_SIZE = 500


def _ms(value: datetime) -> int:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return int(value.timestamp() * 1000)


def _rows(payload: Any) -> list[Mapping[str, Any]]:
    if isinstance(payload, Mapping):
        payload = payload.get("data", [])
    if not isinstance(payload, list):
        raise TronityApiError("unexpected response shape")
    return [row for row in payload if isinstance(row, Mapping)]


class TronityClient:
    """Read access to vehicles, charges, rates and statistics."""

    def __init__(self, auth: TronityAuth, *, sync_min_interval: timedelta | None = None) -> None:
        """Initialize. ``sync_min_interval`` rate-limits :meth:`trigger_sync` per vehicle."""
        self.auth = auth
        self._sync_min_interval = sync_min_interval
        self._last_sync: dict[str, float] = {}

    async def _get(self, path: str, params: Mapping[str, Any] | None = None) -> Any:
        return await self.auth.request("GET", path, params=params)

    async def _post(self, path: str, body: Any, params: Mapping[str, Any] | None = None) -> Any:
        return await self.auth.request("POST", path, json=body, params=params)

    async def _get_all(self, path: str, params: Mapping[str, Any] | None = None) -> list[Any]:
        """Fetch every page of a ``@nestjsx/crud`` collection."""
        rows: list[Mapping[str, Any]] = []
        page = 1
        while True:
            payload = await self._get(path, {**(params or {}), "limit": PAGE_SIZE, "page": page})
            rows.extend(_rows(payload))
            page_count = payload.get("pageCount", 1) if isinstance(payload, Mapping) else 1
            if not isinstance(page_count, int) or page >= page_count:
                return rows
            page += 1

    async def get_user(self) -> User:
        """Logged-in user."""
        return User.from_api(await self._get("/v1/users/me"))

    async def get_driver(self) -> Driver:
        """Driver profile (fleet, payment recipient)."""
        return Driver.from_api(await self._get("/v1/drivers"))

    async def get_vehicles(self) -> list[Vehicle]:
        """All vehicles of the driver."""
        return [Vehicle.from_api(row) for row in await self._get_all("/v1/vehicles")]

    async def get_cards(self) -> list[Card]:
        """Charging rates (home rate incl. price and geofence)."""
        return [Card.from_api(row) for row in _rows(await self._get("/v1/cards"))]

    async def get_addresses(self) -> list[PortalAddress]:
        """Addresses stored in the profile."""
        return [PortalAddress.from_api(row) for row in _rows(await self._get("/v1/addresses"))]

    async def get_charges(
        self,
        vehicle_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Charge]:
        """Charges (optionally of one vehicle) whose start lies in ``[start, end]``."""
        conditions: list[dict[str, Any]] = []
        if vehicle_id:
            conditions.append({"vehicleId": vehicle_id})
        if start:
            conditions.append({"startTime": {"$gte": _ms(start)}})
        if end:
            conditions.append({"startTime": {"$lte": _ms(end)}})
        params: dict[str, Any] = {"sort": "startTime,ASC"}
        if conditions:
            params["s"] = json.dumps({"$and": conditions}, separators=(",", ":"))
        charges = []
        for row in await self._get_all("/v1/charges", params):
            try:
                charges.append(Charge.from_api(row))
            except (KeyError, ValueError) as err:
                _LOGGER.warning("Skipping unparsable charge %s: %s", row.get("id"), err)
        return charges

    async def get_charge(self, charge_id: str) -> Charge:
        """A single charge."""
        return Charge.from_api(await self._get(f"/v1/charges/{charge_id}"))

    async def get_stats(self, vehicle_id: str, start: datetime, end: datetime) -> Stats:
        """Aggregated statistics for a period."""
        body = {"vehicleId": vehicle_id, "from": _ms(start), "to": _ms(end)}
        return Stats.from_api(await self._post("/v1/charges/stats", body))

    async def get_stats_month(
        self, vehicle_id: str, start: datetime, end: datetime, timezone: str = "Europe/Berlin"
    ) -> list[MonthStats]:
        """Statistics per calendar month in ``timezone``."""
        body = {"vehicleId": vehicle_id, "from": _ms(start), "to": _ms(end)}
        payload = await self._post("/v1/charges/stats-month", body, {"timezone": timezone})
        return [MonthStats.from_api(row) for row in _rows(payload)]

    async def get_stats_year(self, vehicle_id: str, timezone: str = "Europe/Berlin") -> list[YearStats]:
        """Statistics per calendar year."""
        payload = await self._post(
            "/v1/charges/stats-year", {"vehicleId": vehicle_id}, {"timezone": timezone}
        )
        return [YearStats.from_api(row) for row in _rows(payload)]

    async def trigger_sync(self, vehicle_id: str) -> bool:
        """Ask TRONITY to pull fresh data from the manufacturer. Returns ``False`` if rate-limited."""
        now = time.monotonic()
        last = self._last_sync.get(vehicle_id)
        if (
            self._sync_min_interval is not None
            and last is not None
            and now - last < self._sync_min_interval.total_seconds()
        ):
            return False
        self._last_sync[vehicle_id] = now
        await self._get(f"/v1/charges/refresh-bmw/{vehicle_id}")
        return True

    async def logout(self) -> None:
        """End the portal session."""
        await self.auth.logout()

    async def close(self) -> None:
        """Release network resources (does not end the portal session)."""
        await self.auth.close()
