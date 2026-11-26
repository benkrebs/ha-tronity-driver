"""Calendar with all charges of a vehicle."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from tronity_driver import Charge, ChargeCategory
from tronity_driver.reconcile import ChargeMatch, UnreimbursedEnergy

from .data import TronityConfigEntry
from .entity import TronityVehicleEntity

TEXT = {
    "de": {
        ChargeCategory.HOME: "Heimladung",
        ChargeCategory.COMPANY: "Firmenladung",
        ChargeCategory.PUBLIC: "Öffentliche Ladung",
        ChargeCategory.PRIVATE: "Private Ladung",
        ChargeCategory.SUPERCHARGER: "Supercharger",
        ChargeCategory.UNASSIGNED: "Ladung",
        "unreimbursed": "Nicht erstattete Heimladung",
        "waiting": "Heimladung (TRONITY ausstehend)",
        "battery": "Batterie",
        "billed": "abgerechnet",
        "measured": "gemessen",
        "deviation": "Abweichung",
        "status": "Abgleich",
        "rate": "Tarif",
    },
    "en": {
        ChargeCategory.HOME: "Home charge",
        ChargeCategory.COMPANY: "Company charge",
        ChargeCategory.PUBLIC: "Public charge",
        ChargeCategory.PRIVATE: "Private charge",
        ChargeCategory.SUPERCHARGER: "Supercharger",
        ChargeCategory.UNASSIGNED: "Charge",
        "unreimbursed": "Unreimbursed home charge",
        "waiting": "Home charge (TRONITY pending)",
        "battery": "battery",
        "billed": "billed",
        "measured": "measured",
        "deviation": "deviation",
        "status": "reconciliation",
        "rate": "rate",
    },
}


def _fmt(value: float | None, digits: int = 2) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


class ChargesCalendar(TronityVehicleEntity, CalendarEntity):
    """All charges of a vehicle (plus measured, unreimbursed home charging)."""

    @property
    def _text(self) -> dict[Any, str]:
        return TEXT["de"] if self.hass.config.language.startswith("de") else TEXT["en"]

    def _charge_event(self, charge: Charge, match: ChargeMatch | None, currency: str) -> CalendarEvent:
        view = self.view
        assert view is not None
        text = self._text
        category = view.data.category(charge)
        card = view.data.cards.get(charge.card_id or "")
        summary = f"{text[category]} {_fmt(charge.energy_kwh)} kWh"
        if charge.cost is not None:
            summary += f" · {_fmt(charge.cost)} {currency}"
        lines = [
            f"SoC {charge.start_level}% → {charge.end_level}%",
            f"{text['battery']} {_fmt(charge.kwh)} kWh, {text['billed']} {_fmt(charge.energy_kwh)} kWh",
        ]
        if charge.avg_kw is not None:
            lines.append(f"Ø {_fmt(charge.avg_kw, 1)} kW {'AC' if charge.ac else 'DC'}")
        if card:
            lines.append(f"{text['rate']}: {card.name}")
        if match is not None:
            lines.append(f"{text['status']}: {match.status.value}")
            if match.ha_kwh is not None:
                lines.append(f"{text['measured']} {_fmt(match.ha_kwh)} kWh")
            if match.delta_kwh is not None:
                lines.append(
                    f"{text['deviation']} {_fmt(match.delta_kwh)} kWh ({_fmt(match.delta_percent, 1)} %)"
                )
        lines.append(f"VIN {view.vehicle.vin} · ID {charge.id}")
        return CalendarEvent(
            start=charge.start,
            end=charge.end if charge.end > charge.start else charge.start + timedelta(minutes=1),
            summary=summary,
            description="\n".join(lines),
            location=str(charge.address) if charge.address else None,
            uid=charge.id,
        )

    def _unreimbursed_event(self, item: UnreimbursedEnergy) -> CalendarEvent:
        text = self._text
        key = "waiting" if item.status.value == "waiting" else "unreimbursed"
        return CalendarEvent(
            start=item.start,
            end=item.end,
            summary=f"{text[key]} {_fmt(item.kwh)} kWh",
            description=f"{text['measured']} {_fmt(item.kwh)} kWh" + (f" · {item.hint}" if item.hint else ""),
            uid=item.session_id,
        )

    def _events(self) -> list[CalendarEvent]:
        view = self.view
        if view is None:
            return []
        reconciliation = self.coordinator.config_entry.runtime_data.reconciliation.data
        matches = {m.charge_id: m for m in reconciliation.charges} if reconciliation else {}
        events = [self._charge_event(c, matches.get(c.id), view.currency) for c in view.charges]
        if reconciliation:
            events += [
                self._unreimbursed_event(item)
                for item in reconciliation.unreimbursed
                if item.vehicle_id == self.vehicle_id
            ]
        return sorted(events, key=lambda e: e.start_datetime_local)

    @property
    def event(self) -> CalendarEvent | None:
        """Most recent charge."""
        events = self._events()
        return events[-1] if events else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Charges overlapping the requested range."""
        return [
            e
            for e in self._events()
            if e.end_datetime_local > start_date and e.start_datetime_local < end_date
        ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TronityConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one calendar per vehicle."""
    portal = entry.runtime_data.coordinator
    known: set[str] = set()

    @callback
    def add_vehicles() -> None:
        new = [vid for vid in portal.data.vehicles if vid not in known] if portal.data else []
        known.update(new)
        async_add_entities(ChargesCalendar(portal, vid, "charges") for vid in new)

    add_vehicles()
    entry.async_on_unload(portal.async_add_listener(add_vehicles))
