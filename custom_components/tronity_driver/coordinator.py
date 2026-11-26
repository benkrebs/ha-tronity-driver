"""Coordinator polling the TRONITY Driver portal."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    Charge,
    MonthStats,
    TronityApiError,
    TronityAuthError,
    TronityClient,
    TronityConnectionError,
    TronityLoginFlowError,
    TronityMfaRequiredError,
    Vehicle,
    YearStats,
)
from .const import (
    CHARGES_LOOKBACK,
    CONF_SCAN_INTERVAL,
    CONF_SYNC_INTERVAL,
    CONF_TRIGGER_SYNC,
    DOMAIN,
    EVENT_TYPE_NEW_CHARGE,
    EVENT_TYPE_NEW_HOME_CHARGE,
    FULL_FETCH_INTERVAL,
    LOGGER,
    RECENT_EVENT_AGE,
)
from .data import TronityConfigEntry, TronityData, TronityStore, month_start, options
from .events import async_emit_event, charge_payload


def _parse(value: object) -> datetime | None:
    return dt_util.parse_datetime(value) if isinstance(value, str) else None


class TronityCoordinator(DataUpdateCoordinator[TronityData]):
    """Fetches vehicles, rates, charges and statistics."""

    config_entry: TronityConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: TronityConfigEntry,
        client: TronityClient,
        store: TronityStore,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} portal",
            update_interval=timedelta(minutes=float(options(entry)[CONF_SCAN_INTERVAL])),
        )
        self.client = client
        self.store = store
        self._had_cache = bool(store.data["charges"])

    async def _async_update_data(self) -> TronityData:
        try:
            data = await self._fetch()
        except TronityMfaRequiredError as err:
            self._issue("mfa_required")
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="mfa_required") from err
        except TronityAuthError as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="invalid_auth") from err
        except TronityLoginFlowError as err:
            self._issue("login_flow_changed")
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="login_flow_changed") from err
        except (TronityConnectionError, TronityApiError) as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        for issue in ("mfa_required", "login_flow_changed"):
            ir.async_delete_issue(self.hass, DOMAIN, f"{issue}_{self.config_entry.entry_id}")
        return data

    def _issue(self, key: str) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            f"{key}_{self.config_entry.entry_id}",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=key,
            translation_placeholders={"title": self.config_entry.title},
        )

    async def _fetch(self) -> TronityData:
        now = dt_util.utcnow()
        opts = options(self.config_entry)
        store = self.store

        user = await self.client.get_user()
        try:
            driver = await self.client.get_driver()
        except TronityApiError:
            driver = None
        active = {v.id: v for v in await self.client.get_vehicles()}
        # vehicles that left the portal (e.g. vehicle change) stay with all their data
        known: dict[str, dict[str, object]] = store.data.setdefault("vehicles", {})
        known.update({vid: dict(v.raw) for vid, v in active.items()})
        retired = {vid: Vehicle.from_api(raw) for vid, raw in known.items() if vid not in active}
        vehicles = {**retired, **active}

        if opts[CONF_TRIGGER_SYNC]:
            interval = timedelta(minutes=float(opts[CONF_SYNC_INTERVAL]))
            for vehicle in active.values():
                if vehicle.offline or vehicle.paused or vehicle.archived:
                    continue
                last = _parse(store.data["last_sync"].get(vehicle.id))
                if last and now - last < interval:
                    continue
                store.data["last_sync"][vehicle.id] = now.isoformat()
                try:
                    await self.client.trigger_sync(vehicle.id)
                except (TronityApiError, TronityConnectionError) as err:
                    LOGGER.debug("OEM sync trigger for %s failed: %s", vehicle.name, err)

        cards = {c.id: c for c in await self.client.get_cards()}

        cache: dict[str, dict[str, object]] = store.data["charges"]
        last_full = _parse(store.data.get("last_full_fetch"))
        full = not cache or last_full is None or now - last_full >= FULL_FETCH_INTERVAL
        since = None if full else now - CHARGES_LOOKBACK
        fetched = await self.client.get_charges(start=since)
        previous_ids = set(cache)
        since_ms = since.timestamp() * 1000 if since else None
        # Charges of vehicles still in the portal are replaced by the portal's view (merged/deleted
        # charges disappear); charges of vehicles that left the portal are kept forever.
        new_cache = {
            cid: raw
            for cid, raw in cache.items()
            if raw.get("vehicleId") not in active
            or (since_ms is not None and float(raw.get("startTime") or 0) < since_ms)  # type: ignore[arg-type]
        }
        new_cache.update({c.id: dict(c.raw) for c in fetched})
        if full:
            store.data["last_full_fetch"] = now.isoformat()
        store.data["charges"] = new_cache

        charges: dict[str, Charge] = {}
        for cid, raw in new_cache.items():
            try:
                charges[cid] = Charge.from_api(raw)
            except (KeyError, ValueError):
                LOGGER.debug("Ignoring unparsable cached charge %s", cid)

        month_stats: dict[str, dict[str, MonthStats]] = {}
        year_stats: dict[str, dict[int, YearStats]] = {}
        timezone = self.hass.config.time_zone
        for vehicle in active.values():
            try:
                months = await self.client.get_stats_month(vehicle.id, month_start(now, -1), now, timezone)
                years = await self.client.get_stats_year(vehicle.id, timezone)
            except TronityApiError as err:
                LOGGER.debug("No statistics for %s: %s", vehicle.name, err)
                continue
            month_stats[vehicle.id] = {f"{m.year:04d}-{m.month:02d}": m for m in months}
            year_stats[vehicle.id] = {y.year: y for y in years}

        data = TronityData(
            user=user,
            driver=driver,
            vehicles=vehicles,
            cards=cards,
            charges=charges,
            month_stats=month_stats,
            year_stats=year_stats,
            fetched_at=now,
            retired=set(retired),
        )

        for cid in sorted(set(new_cache) - previous_ids):
            charge = charges.get(cid)
            if charge is None:
                continue
            fire = self._had_cache and now - charge.end < RECENT_EVENT_AGE
            payload = charge_payload(charge, data)
            async_emit_event(
                self.hass,
                self.config_entry,
                store,
                key=f"charge:{cid}",
                vehicle_id=charge.vehicle_id,
                event_type=EVENT_TYPE_NEW_CHARGE,
                data=payload,
                fire=fire,
            )
            if charge.is_home(cards):
                async_emit_event(
                    self.hass,
                    self.config_entry,
                    store,
                    key=f"home:{cid}",
                    vehicle_id=charge.vehicle_id,
                    event_type=EVENT_TYPE_NEW_HOME_CHARGE,
                    data=payload,
                    fire=fire,
                )
        self._had_cache = True
        store.save()
        return data
