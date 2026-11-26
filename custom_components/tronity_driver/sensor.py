"""Sensors of the TRONITY Driver integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfEnergy, UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .api import ChargeCategory
from .api.reconcile import ChargePointMonth, HomeChargingState, SessionAssignment
from .const import CONF_PRICE_ENTITY, CONF_PRICE_FIXED
from .coordinator import TronityCoordinator
from .data import (
    TronityConfigEntry,
    allowed_charge_points,
    charge_points,
    month_key,
    month_start,
    vehicle_mappings,
)
from .entity import (
    ChargePointEntity,
    ReconView,
    TronityVehicleEntity,
    VehicleReconEntity,
    VehicleView,
)
from .events import charge_payload, match_payload
from .live import ChargePointTracker
from .reconciliation import ReconciliationCoordinator

type Value = StateType | datetime


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def _month_reset(view: VehicleView | ReconView) -> datetime:
    return month_start(view.now)


def _year_reset(view: VehicleView) -> datetime:
    return dt_util.as_local(view.now).replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)


# --------------------------------------------------------------------------- vehicle (portal)


@dataclass(frozen=True, kw_only=True)
class VehicleSensorDescription(SensorEntityDescription):
    """Sensor fed by portal data."""

    value_fn: Callable[[VehicleView], Value]
    attr_fn: Callable[[VehicleView], dict[str, Any] | None] = lambda _: None
    last_reset_fn: Callable[[VehicleView], datetime] | None = None
    currency: bool = False


def _month_count(view: VehicleView, offset: int = 0) -> int:
    stats = view.stats(offset)
    return stats.total if stats else len(view.in_month(view.charges, offset))


def _month_home_count(view: VehicleView) -> int:
    stats = view.stats()
    return stats.total_home if stats else len(view.in_month(view.homes))


def _month_energy(view: VehicleView, home: bool, offset: int = 0) -> float:
    stats = view.stats(offset)
    if stats:
        return round(stats.home_kwh if home else stats.kwh, 3)
    charges = view.in_month(view.homes if home else view.charges, offset)
    return round(sum(c.energy_kwh for c in charges), 3)


def _month_refund(view: VehicleView, offset: int = 0) -> float:
    stats = view.stats(offset)
    if stats:
        return round(stats.home_cost, 2)
    return round(sum(c.cost or 0.0 for c in view.in_month(view.homes, offset)), 2)


def _category_counts(view: VehicleView) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for charge in view.in_month(view.charges):
        key = view.data.category(charge).value
        counts[key] = counts.get(key, 0) + 1
    return {"by_category": counts}


def _avg_home(view: VehicleView) -> float | None:
    count = _month_home_count(view)
    return round(_month_energy(view, True) / count, 3) if count else None


def _loss_factor(view: VehicleView) -> float | None:
    homes = [c for c in view.in_month(view.homes) if c.kwh]
    battery = sum(c.kwh or 0.0 for c in homes)
    if battery <= 0:
        return None
    return round((sum(c.energy_kwh for c in homes) / battery - 1) * 100, 1)


def _duration_month(view: VehicleView) -> float:
    stats = view.stats()
    if stats:
        return round(stats.duration.total_seconds() / 3600, 2)
    return round(sum(c.duration.total_seconds() for c in view.in_month(view.charges)) / 3600, 2)


def _odometer(view: VehicleView) -> float | None:
    values = [c.odometer for c in view.charges if c.odometer]
    return round(values[-1], 1) if values else None


def _home_tariff(view: VehicleView) -> float | None:
    card = view.data.home_card(view.vehicle.id)
    return card.price_per_kwh(True) if card else None


VEHICLE_SENSORS: tuple[VehicleSensorDescription, ...] = (
    VehicleSensorDescription(
        key="last_charge_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda v: _round(v.last.energy_kwh) if v.last else None,
        attr_fn=lambda v: charge_payload(v.last, v.data) if v.last else None,
    ),
    VehicleSensorDescription(
        key="last_charge_cost",
        device_class=SensorDeviceClass.MONETARY,
        currency=True,
        suggested_display_precision=2,
        value_fn=lambda v: _round(v.last.cost, 2) if v.last else None,
    ),
    VehicleSensorDescription(
        key="last_charge_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda v: v.last.end if v.last else None,
    ),
    VehicleSensorDescription(
        key="last_charge_category",
        device_class=SensorDeviceClass.ENUM,
        options=[c.value for c in ChargeCategory],
        value_fn=lambda v: v.data.category(v.last).value if v.last else None,
    ),
    VehicleSensorDescription(
        key="last_charge_location",
        value_fn=lambda v: str(v.last.address)[:255] if v.last and v.last.address else None,
        attr_fn=lambda v: {"latitude": v.last.latitude, "longitude": v.last.longitude} if v.last else None,
    ),
    VehicleSensorDescription(
        key="last_home_charge_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda v: _round(v.last_home.energy_kwh) if v.last_home else None,
        attr_fn=lambda v: charge_payload(v.last_home, v.data) if v.last_home else None,
    ),
    VehicleSensorDescription(
        key="last_home_charge_cost",
        device_class=SensorDeviceClass.MONETARY,
        currency=True,
        suggested_display_precision=2,
        value_fn=lambda v: _round(v.last_home.cost, 2) if v.last_home else None,
    ),
    VehicleSensorDescription(
        key="last_home_charge_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda v: v.last_home.end if v.last_home else None,
    ),
    VehicleSensorDescription(
        key="charges_month",
        state_class=SensorStateClass.TOTAL,
        value_fn=_month_count,
        attr_fn=_category_counts,
        last_reset_fn=_month_reset,
    ),
    VehicleSensorDescription(
        key="home_charges_month",
        state_class=SensorStateClass.TOTAL,
        value_fn=_month_home_count,
        last_reset_fn=_month_reset,
    ),
    VehicleSensorDescription(
        key="energy_month",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda v: _month_energy(v, False),
        last_reset_fn=_month_reset,
    ),
    VehicleSensorDescription(
        key="home_energy_month",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda v: _month_energy(v, True),
        last_reset_fn=_month_reset,
    ),
    VehicleSensorDescription(
        key="refund_month",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        currency=True,
        suggested_display_precision=2,
        value_fn=_month_refund,
        last_reset_fn=_month_reset,
    ),
    VehicleSensorDescription(
        key="refund_previous_month",
        device_class=SensorDeviceClass.MONETARY,
        currency=True,
        suggested_display_precision=2,
        value_fn=lambda v: _month_refund(v, -1),
    ),
    VehicleSensorDescription(
        key="home_energy_previous_month",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda v: _month_energy(v, True, -1),
    ),
    VehicleSensorDescription(
        key="refund_year",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        currency=True,
        suggested_display_precision=2,
        value_fn=lambda v: round(sum(c.cost or 0.0 for c in v.in_year(v.homes)), 2),
        last_reset_fn=_year_reset,
    ),
    VehicleSensorDescription(
        key="home_energy_year",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda v: round(sum(c.energy_kwh for c in v.in_year(v.homes)), 3),
        last_reset_fn=_year_reset,
    ),
    VehicleSensorDescription(
        key="energy_year",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda v: round(sum(c.energy_kwh for c in v.in_year(v.charges)), 3),
        last_reset_fn=_year_reset,
    ),
    VehicleSensorDescription(
        key="avg_home_charge_energy_month",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=_avg_home,
    ),
    VehicleSensorDescription(
        key="loss_factor_month",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_loss_factor,
    ),
    VehicleSensorDescription(
        key="charging_duration_month",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        value_fn=_duration_month,
        last_reset_fn=_month_reset,
    ),
    VehicleSensorDescription(
        key="home_tariff",
        suggested_display_precision=3,
        value_fn=_home_tariff,
        attr_fn=lambda v: (
            {"rate": c.name, "valid_until": c.end_date.isoformat() if c.end_date else None}
            if (c := v.data.home_card(v.vehicle.id))
            else None
        ),
    ),
    VehicleSensorDescription(
        key="odometer",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        value_fn=_odometer,
    ),
    VehicleSensorDescription(
        key="battery_capacity",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda v: v.vehicle.battery_kwh,
    ),
    VehicleSensorDescription(
        key="last_sync",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda v: v.vehicle.last_sync_at,
        attr_fn=lambda v: {
            "fleet": v.vehicle.fleet_name,
            "tcu": v.vehicle.use_tcu,
            "in_portal": v.vehicle.id not in v.data.retired,
        },
    ),
)


class TronityVehicleSensor(TronityVehicleEntity, SensorEntity):
    """Portal sensor of a vehicle."""

    entity_description: VehicleSensorDescription
    _unrecorded_attributes = frozenset({"id", "latitude", "longitude", "by_category"})

    def __init__(
        self, coordinator: TronityCoordinator, vehicle_id: str, description: VehicleSensorDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, vehicle_id, description.key)
        self.entity_description = description
        if description.key == "home_tariff":
            self._attr_native_unit_of_measurement = f"{coordinator.data.user.currency}/kWh"
        elif description.currency:
            self._attr_native_unit_of_measurement = coordinator.data.user.currency

    @property
    def native_value(self) -> Value:
        """State."""
        view = self.view
        return self.entity_description.value_fn(view) if view else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Attributes."""
        view = self.view
        return self.entity_description.attr_fn(view) if view else None

    @property
    def last_reset(self) -> datetime | None:
        """Start of the accumulation period."""
        view = self.view
        if view and self.entity_description.last_reset_fn:
            return self.entity_description.last_reset_fn(view)
        return None


# --------------------------------------------------------------------------- reconciliation


@dataclass(frozen=True, kw_only=True)
class ReconSensorDescription(SensorEntityDescription):
    """Sensor fed by the reconciliation."""

    value_fn: Callable[[ReconView], Value]
    attr_fn: Callable[[ReconView], dict[str, Any] | None] = lambda _: None
    monthly: bool = False
    currency: bool = False
    needs_price: bool = False


def _last_matched_attr(view: ReconView) -> dict[str, Any] | None:
    match = view.result.last_match(view.vehicle_id, matched_only=True)
    return match_payload(match) if match else None


def _last_matched(view: ReconView, field: str, digits: int) -> float | None:
    match = view.result.last_match(view.vehicle_id, matched_only=True)
    return _round(getattr(match, field), digits) if match else None


def _state_attr(view: ReconView) -> dict[str, Any] | None:
    _, item = view.result.home_charging_state(view.vehicle_id)
    return match_payload(item) if item else None


RECON_SENSORS: tuple[ReconSensorDescription, ...] = (
    ReconSensorDescription(
        key="home_charging_state",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in HomeChargingState],
        value_fn=lambda v: v.state.value if v.state else None,
        attr_fn=_state_attr,
    ),
    ReconSensorDescription(
        key="last_deviation_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda v: _last_matched(v, "delta_percent", 2),
        attr_fn=_last_matched_attr,
    ),
    ReconSensorDescription(
        key="last_deviation_energy",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda v: _last_matched(v, "delta_kwh", 3),
    ),
    ReconSensorDescription(
        key="last_deviation_cost",
        currency=True,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda v: _last_matched(v, "delta_cost", 2),
    ),
    ReconSensorDescription(
        key="deviation_month_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda v: _round(v.month().deviation_percent, 2),
        attr_fn=lambda v: {
            "matched_charges": v.month().matched_charges,
            "status_counts": v.month().status_counts,
            "tronity_kwh": round(v.month().matched_tronity_kwh, 3),
            "measured_kwh": round(v.month().matched_ha_kwh, 3),
        },
    ),
    ReconSensorDescription(
        key="deviation_month_energy",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        monthly=True,
        value_fn=lambda v: round(v.month().deviation_kwh, 3),
    ),
    ReconSensorDescription(
        key="deviation_month_cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        currency=True,
        suggested_display_precision=2,
        monthly=True,
        value_fn=lambda v: round(v.month().deviation_cost, 2),
    ),
    ReconSensorDescription(
        key="measured_home_energy_month",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        monthly=True,
        value_fn=lambda v: round(v.month().measured_kwh, 3),
    ),
    ReconSensorDescription(
        key="measured_sessions_month",
        state_class=SensorStateClass.TOTAL,
        monthly=True,
        value_fn=lambda v: v.month().measured_sessions,
    ),
    ReconSensorDescription(
        key="not_reimbursed_month_count",
        state_class=SensorStateClass.TOTAL,
        monthly=True,
        value_fn=lambda v: v.month().not_reimbursed_count,
        attr_fn=lambda v: {"waiting": v.month().waiting_count},
    ),
    ReconSensorDescription(
        key="not_reimbursed_month_energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        monthly=True,
        value_fn=lambda v: round(v.month().not_reimbursed_kwh, 3),
    ),
    ReconSensorDescription(
        key="not_reimbursed_month_cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        currency=True,
        suggested_display_precision=2,
        monthly=True,
        value_fn=lambda v: round(v.month().not_reimbursed_cost, 2),
    ),
    ReconSensorDescription(
        key="actual_cost_month",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        currency=True,
        suggested_display_precision=2,
        monthly=True,
        needs_price=True,
        value_fn=lambda v: _round(v.month().actual_cost, 2),
    ),
    ReconSensorDescription(
        key="refund_balance_month",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        currency=True,
        suggested_display_precision=2,
        monthly=True,
        needs_price=True,
        value_fn=lambda v: _round(v.month().balance, 2),
    ),
)


class VehicleReconSensor(VehicleReconEntity, SensorEntity):
    """Reconciliation sensor of a vehicle."""

    entity_description: ReconSensorDescription
    _unrecorded_attributes = frozenset(
        {"charge_id", "session_id", "session_ids", "window_start", "window_end", "status_counts"}
    )

    def __init__(
        self,
        coordinator: ReconciliationCoordinator,
        portal: TronityCoordinator,
        mapping: ConfigSubentry,
        vehicle_id: str,
        trackers: list[ChargePointTracker],
        description: ReconSensorDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, portal, mapping, vehicle_id, trackers, description.key)
        self.entity_description = description
        if description.currency:
            self._attr_native_unit_of_measurement = self.view.currency

    @property
    def native_value(self) -> Value:
        """State."""
        return self.entity_description.value_fn(self.view)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Attributes."""
        return self.entity_description.attr_fn(self.view)

    @property
    def last_reset(self) -> datetime | None:
        """Start of the month for monthly totals."""
        return _month_reset(self.view) if self.entity_description.monthly else None


# --------------------------------------------------------------------------- charge point


@dataclass(frozen=True, kw_only=True)
class ChargePointSensorDescription(SensorEntityDescription):
    """Sensor of a charge point."""

    value_fn: Callable[[ChargePointSensor], Value]
    attr_fn: Callable[[ChargePointSensor], dict[str, Any] | None] = lambda _: None
    monthly: bool = False


def _cp_month(entity: ChargePointSensor) -> ChargePointMonth:
    result = entity.coordinator.data
    key = month_key(entity.now)
    if result is None:
        return ChargePointMonth(month=key)
    return result.charge_point_month(entity.charge_point_id, key)


def _last_session(entity: ChargePointSensor) -> SessionAssignment | None:
    result = entity.coordinator.data
    return result.last_session(entity.charge_point_id) if result else None


CHARGE_POINT_SENSORS: tuple[ChargePointSensorDescription, ...] = (
    ChargePointSensorDescription(
        key="session_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda e: round(e.tracker.session.kwh, 3) if e.tracker.session else 0.0,
        attr_fn=lambda e: {"start": e.tracker.session.start.isoformat()} if e.tracker.session else None,
    ),
    ChargePointSensorDescription(
        key="session_vehicle",
        value_fn=lambda e: e.vehicle_name(e.tracker.vehicle_id) if e.tracker.session else None,
    ),
    ChargePointSensorDescription(
        key="last_session_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda e: round(s.kwh, 3) if (s := _last_session(e)) else None,
        attr_fn=lambda e: (
            {
                "start": s.start.isoformat(),
                "end": s.end.isoformat(),
                "reason": s.reason,
                "matched_kwh": round(s.matched_kwh, 3),
                "actual_cost": _round(s.actual_cost, 2),
            }
            if (s := _last_session(e))
            else None
        ),
    ),
    ChargePointSensorDescription(
        key="last_session_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda e: s.end if (s := _last_session(e)) else None,
    ),
    ChargePointSensorDescription(
        key="last_session_vehicle",
        value_fn=lambda e: e.vehicle_name(s.vehicle_id) if (s := _last_session(e)) else None,
    ),
    ChargePointSensorDescription(
        key="sessions_month",
        state_class=SensorStateClass.TOTAL,
        monthly=True,
        value_fn=lambda e: _cp_month(e).sessions,
    ),
    ChargePointSensorDescription(
        key="energy_month",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        monthly=True,
        value_fn=lambda e: round(_cp_month(e).kwh, 3),
        attr_fn=lambda e: {"data_quality": e.coordinator.quality.get(e.charge_point_id)},
    ),
    ChargePointSensorDescription(
        key="unassigned_energy_month",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        monthly=True,
        value_fn=lambda e: round(_cp_month(e).unassigned_kwh, 3),
        attr_fn=lambda e: {"sessions": _cp_month(e).unassigned_sessions},
    ),
)


class ChargePointSensor(ChargePointEntity, SensorEntity):
    """Sensor of a charge point."""

    entity_description: ChargePointSensorDescription

    def __init__(
        self,
        coordinator: ReconciliationCoordinator,
        portal: TronityCoordinator,
        subentry: ConfigSubentry,
        tracker: ChargePointTracker,
        description: ChargePointSensorDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, portal, subentry, tracker, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Value:
        """State."""
        return self.entity_description.value_fn(self)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Attributes."""
        return self.entity_description.attr_fn(self)

    @property
    def last_reset(self) -> datetime | None:
        """Start of the month for monthly totals."""
        return month_start(self.now) if self.entity_description.monthly else None


# --------------------------------------------------------------------------- setup


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TronityConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    runtime = entry.runtime_data
    portal = runtime.coordinator
    known: set[str] = set()

    @callback
    def add_vehicles() -> None:
        new = [vid for vid in portal.data.vehicles if vid not in known] if portal.data else []
        known.update(new)
        async_add_entities(
            TronityVehicleSensor(portal, vid, description) for vid in new for description in VEHICLE_SENSORS
        )

    add_vehicles()
    entry.async_on_unload(portal.async_add_listener(add_vehicles))

    cps = charge_points(entry)
    for vehicle_id, mapping in vehicle_mappings(entry).items():
        allowed = allowed_charge_points(entry, mapping)
        trackers = [runtime.trackers[cp] for cp in allowed if cp in runtime.trackers]
        has_price = any(
            cps[cp].data.get(CONF_PRICE_ENTITY) or cps[cp].data.get(CONF_PRICE_FIXED) is not None
            for cp in allowed
        )
        async_add_entities(
            [
                VehicleReconSensor(
                    runtime.reconciliation,
                    portal,
                    mapping,
                    vehicle_id,
                    trackers,
                    description=description,
                )
                for description in RECON_SENSORS
                if has_price or not description.needs_price
            ]
        )
    for cp_id, subentry in cps.items():
        async_add_entities(
            [
                ChargePointSensor(
                    runtime.reconciliation,
                    portal,
                    subentry,
                    runtime.trackers[cp_id],
                    description=description,
                )
                for description in CHARGE_POINT_SENSORS
            ],
            config_subentry_id=cp_id,
        )
