"""Binary sensors of the TRONITY Driver integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SYNC_STALE_AFTER
from .data import TronityConfigEntry, allowed_charge_points, charge_points, vehicle_mappings
from .entity import ChargePointEntity, TronityVehicleEntity, VehicleReconEntity

SYNC_STALE = BinarySensorEntityDescription(
    key="sync_stale",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
)
HOME_CHARGING = BinarySensorEntityDescription(
    key="home_charging", device_class=BinarySensorDeviceClass.BATTERY_CHARGING
)
RECON_PROBLEM = BinarySensorEntityDescription(
    key="reconciliation_problem", device_class=BinarySensorDeviceClass.PROBLEM
)
CP_CHARGING = BinarySensorEntityDescription(
    key="charging", device_class=BinarySensorDeviceClass.BATTERY_CHARGING
)


class SyncStaleBinarySensor(TronityVehicleEntity, BinarySensorEntity):
    """On if TRONITY did not receive data from the manufacturer for a day."""

    entity_description = SYNC_STALE

    @property
    def is_on(self) -> bool | None:
        """State."""
        view = self.view
        if view is None or view.vehicle.last_sync_at is None:
            return None
        return view.now - view.vehicle.last_sync_at > SYNC_STALE_AFTER


class HomeChargingBinarySensor(VehicleReconEntity, BinarySensorEntity):
    """On while a charge point charges this vehicle."""

    entity_description = HOME_CHARGING

    @property
    def is_on(self) -> bool:
        """State."""
        return self.view.charging

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Running session."""
        for tracker in self.trackers:
            if tracker.session and tracker.vehicle_id == self.vehicle_id:
                return {
                    "charge_point": tracker.subentry.title,
                    "start": tracker.session.start.isoformat(),
                    "energy_kwh": round(tracker.session.kwh, 3),
                }
        return None


class ReconciliationProblemBinarySensor(VehicleReconEntity, BinarySensorEntity):
    """On if the current month has deviations or unreimbursed energy."""

    entity_description = RECON_PROBLEM
    _unrecorded_attributes = frozenset({"items"})

    @property
    def is_on(self) -> bool:
        """State."""
        return bool(self.view.problems)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Findings."""
        return {"items": self.view.problems}


class ChargePointChargingBinarySensor(ChargePointEntity, BinarySensorEntity):
    """On while the charge point delivers energy."""

    entity_description = CP_CHARGING

    @property
    def is_on(self) -> bool:
        """State."""
        return self.tracker.charging

    @property
    def available(self) -> bool:
        """Available while the meter reports."""
        return self.tracker.available


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TronityConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors."""
    runtime = entry.runtime_data
    portal = runtime.coordinator
    known: set[str] = set()

    @callback
    def add_vehicles() -> None:
        new = [vid for vid in portal.data.vehicles if vid not in known] if portal.data else []
        known.update(new)
        async_add_entities(SyncStaleBinarySensor(portal, vid, SYNC_STALE.key) for vid in new)

    add_vehicles()
    entry.async_on_unload(portal.async_add_listener(add_vehicles))

    for vehicle_id, mapping in vehicle_mappings(entry).items():
        trackers = [
            runtime.trackers[cp] for cp in allowed_charge_points(entry, mapping) if cp in runtime.trackers
        ]
        args = (runtime.reconciliation, portal, mapping, vehicle_id, trackers)
        async_add_entities(
            [
                HomeChargingBinarySensor(*args, HOME_CHARGING.key),
                ReconciliationProblemBinarySensor(*args, RECON_PROBLEM.key),
            ]
        )
    for cp_id, subentry in charge_points(entry).items():
        async_add_entities(
            [
                ChargePointChargingBinarySensor(
                    runtime.reconciliation, portal, subentry, runtime.trackers[cp_id], CP_CHARGING.key
                )
            ],
            config_subentry_id=cp_id,
        )
