"""Event entity per vehicle: new charges and reconciliation findings."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import EVENT_TYPES, signal_event
from .data import TronityConfigEntry
from .entity import TronityVehicleEntity


class ChargeEventEntity(TronityVehicleEntity, EventEntity):
    """Fires on new charges, deviations and unreimbursed energy."""

    _attr_event_types = EVENT_TYPES
    _unrecorded_attributes = frozenset({"id", "session_id", "charge_id", "latitude", "longitude"})

    async def async_added_to_hass(self) -> None:
        """Subscribe to the integration's event signal."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_event(self.coordinator.config_entry.entry_id),
                self._handle_event,
            )
        )

    @callback
    def _handle_event(self, vehicle_id: str, event_type: str, payload: dict[str, Any]) -> None:
        if vehicle_id != self.vehicle_id:
            return
        self._trigger_event(event_type, payload)
        self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TronityConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one event entity per vehicle."""
    portal = entry.runtime_data.coordinator
    known: set[str] = set()

    @callback
    def add_vehicles() -> None:
        new = [vid for vid in portal.data.vehicles if vid not in known] if portal.data else []
        known.update(new)
        async_add_entities(ChargeEventEntity(portal, vid, "charge") for vid in new)

    add_vehicles()
    entry.async_on_unload(portal.async_add_listener(add_vehicles))
