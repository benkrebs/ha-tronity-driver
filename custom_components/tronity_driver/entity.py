"""Base entities and view helpers."""

from __future__ import annotations

from datetime import datetime
from functools import cached_property

from homeassistant.config_entries import ConfigSubentry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from tronity_driver import Charge, MonthStats, Vehicle
from tronity_driver.reconcile import ChargeStatus, HomeChargingState, ReconcileResult, VehicleMonth

from .const import CONF_VIN, DOMAIN
from .coordinator import TronityCoordinator
from .data import TronityData, month_key, month_start
from .live import ChargePointTracker
from .reconciliation import ReconciliationCoordinator


def vehicle_device_info(vin: str, vehicle: Vehicle | None, portal_url: str | None) -> DeviceInfo:
    """Device of a TRONITY vehicle."""
    info = DeviceInfo(identifiers={(DOMAIN, vin)}, serial_number=vin)
    if vehicle is not None:
        info["name"] = vehicle.name
        info["manufacturer"] = vehicle.manufacturer or "TRONITY"
        info["model"] = vehicle.model
    if portal_url:
        info["configuration_url"] = portal_url
    return info


def charge_point_device_info(subentry: ConfigSubentry) -> DeviceInfo:
    """Device of a charge point."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"cp_{subentry.subentry_id}")},
        name=subentry.title,
        model="Charge point",
        manufacturer="TRONITY Driver",
        entry_type=DeviceEntryType.SERVICE,
    )


class VehicleView:
    """Derived values of a vehicle for the entity value functions."""

    def __init__(self, data: TronityData, vehicle: Vehicle) -> None:
        """Initialize."""
        self.data = data
        self.vehicle = vehicle
        self.now = dt_util.utcnow()
        self.currency = data.user.currency

    @cached_property
    def charges(self) -> list[Charge]:
        """All charges, oldest first."""
        return self.data.charges_of(self.vehicle.id)

    @cached_property
    def homes(self) -> list[Charge]:
        """Home charges."""
        return [c for c in self.charges if c.is_home(self.data.cards)]

    @property
    def last(self) -> Charge | None:
        """Latest charge."""
        return self.charges[-1] if self.charges else None

    @property
    def last_home(self) -> Charge | None:
        """Latest home charge."""
        return self.homes[-1] if self.homes else None

    def stats(self, offset: int = 0) -> MonthStats | None:
        """Portal statistics of the current (0) or previous (-1) month."""
        key = month_key(month_start(self.now, offset))
        return self.data.month_stats.get(self.vehicle.id, {}).get(key)

    def in_month(self, charges: list[Charge], offset: int = 0) -> list[Charge]:
        """Charges that started in the current (0) or previous (-1) month."""
        key = month_key(month_start(self.now, offset))
        return [c for c in charges if month_key(c.start) == key]

    def in_year(self, charges: list[Charge]) -> list[Charge]:
        """Charges of the current year."""
        year = dt_util.as_local(self.now).year
        return [c for c in charges if dt_util.as_local(c.start).year == year]


class ReconView:
    """Reconciliation values of a vehicle."""

    def __init__(
        self,
        result: ReconcileResult | None,
        vehicle_id: str,
        trackers: list[ChargePointTracker],
        currency: str,
    ) -> None:
        """Initialize."""
        self.result = result or ReconcileResult()
        self.vehicle_id = vehicle_id
        self.trackers = trackers
        self.currency = currency
        self.now = dt_util.utcnow()

    @property
    def charging(self) -> bool:
        """A charge point currently charges this vehicle."""
        return any(t.charging and t.vehicle_id == self.vehicle_id for t in self.trackers)

    def month(self, offset: int = 0) -> VehicleMonth:
        """Reconciliation figures of a month."""
        return self.result.vehicle_month(self.vehicle_id, month_key(month_start(self.now, offset)))

    @property
    def state(self) -> HomeChargingState | None:
        """State of the latest home charging process."""
        if self.charging:
            return HomeChargingState.CHARGING
        return self.result.home_charging_state(self.vehicle_id)[0]

    @property
    def problems(self) -> list[dict[str, object]]:
        """Findings of the current month."""
        key = month_key(self.now)
        items: list[dict[str, object]] = []
        for match in self.result.charges:
            if (
                match.vehicle_id == self.vehicle_id
                and month_key(match.start) == key
                and match.status in (ChargeStatus.DEVIATION, ChargeStatus.TRONITY_ONLY)
            ):
                items.append(
                    {
                        "type": match.status.value,
                        "charge_id": match.charge_id,
                        "start": match.start.isoformat(),
                        "tronity_kwh": round(match.tronity_kwh, 3),
                        "measured_kwh": round(match.ha_kwh, 3) if match.ha_kwh is not None else None,
                        "delta_percent": round(match.delta_percent, 1)
                        if match.delta_percent is not None
                        else None,
                    }
                )
        for item in self.result.unreimbursed:
            if (
                item.vehicle_id == self.vehicle_id
                and month_key(item.start) == key
                and item.status.value == "not_reimbursed"
            ):
                items.append(
                    {
                        "type": "not_reimbursed",
                        "session_id": item.session_id,
                        "start": item.start.isoformat(),
                        "measured_kwh": round(item.kwh, 3),
                        "hint": item.hint,
                    }
                )
        return items


class TronityVehicleEntity(CoordinatorEntity[TronityCoordinator]):
    """Entity of a TRONITY vehicle backed by the portal coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TronityCoordinator, vehicle_id: str, key: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.vehicle_id = vehicle_id
        vehicle = coordinator.data.vehicles[vehicle_id]
        self._attr_translation_key = key
        self._attr_unique_id = f"{vehicle.vin}_{key}"
        self._attr_device_info = vehicle_device_info(vehicle.vin, vehicle, coordinator.client.auth.portal_url)

    @property
    def view(self) -> VehicleView | None:
        """Derived values (``None`` if the vehicle disappeared)."""
        data = self.coordinator.data
        vehicle = data.vehicles.get(self.vehicle_id) if data else None
        return VehicleView(data, vehicle) if data and vehicle else None

    @property
    def available(self) -> bool:
        """Available while the vehicle exists in the portal."""
        return super().available and self.view is not None


class VehicleReconEntity(CoordinatorEntity[ReconciliationCoordinator]):
    """Reconciliation entity on the device of a mapped vehicle."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ReconciliationCoordinator,
        portal: TronityCoordinator,
        mapping: ConfigSubentry,
        vehicle_id: str,
        trackers: list[ChargePointTracker],
        key: str,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.portal = portal
        self.vehicle_id = vehicle_id
        self.trackers = trackers
        vin: str = mapping.data[CONF_VIN]
        vehicle = portal.data.vehicles.get(vehicle_id) if portal.data else None
        self._attr_translation_key = key
        self._attr_unique_id = f"{vin}_{key}"
        self._attr_device_info = vehicle_device_info(vin, vehicle, portal.client.auth.portal_url)

    @property
    def view(self) -> ReconView:
        """Reconciliation values."""
        currency = self.portal.data.user.currency if self.portal.data else "EUR"
        return ReconView(self.coordinator.data, self.vehicle_id, self.trackers, currency)

    async def async_added_to_hass(self) -> None:
        """Also follow the live trackers."""
        await super().async_added_to_hass()
        for tracker in self.trackers:
            self.async_on_remove(tracker.async_add_listener(self.async_write_ha_state))


class ChargePointEntity(CoordinatorEntity[ReconciliationCoordinator]):
    """Entity of a charge point."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ReconciliationCoordinator,
        portal: TronityCoordinator,
        subentry: ConfigSubentry,
        tracker: ChargePointTracker,
        key: str,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.portal = portal
        self.tracker = tracker
        self.charge_point_id = subentry.subentry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"cp_{subentry.subentry_id}_{key}"
        self._attr_device_info = charge_point_device_info(subentry)

    def vehicle_name(self, vehicle_id: str | None) -> str | None:
        """Display name of a TRONITY vehicle."""
        if vehicle_id is None:
            return None
        data = self.portal.data
        vehicle = data.vehicles.get(vehicle_id) if data else None
        return vehicle.name if vehicle else vehicle_id

    @property
    def now(self) -> datetime:
        """Current time."""
        return dt_util.utcnow()

    async def async_added_to_hass(self) -> None:
        """Also follow the live tracker."""
        await super().async_added_to_hass()
        self.async_on_remove(self.tracker.async_add_listener(self.async_write_ha_state))
