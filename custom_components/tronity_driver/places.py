"""Places of charges: Home Assistant zones."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .api.reconcile import GEOCODING_SLACK_M, distance_m


def ha_zones(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Zones of Home Assistant (home first), used to place charges."""
    zones = []
    for state in hass.states.async_all("zone"):
        lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
        if lat is None or lon is None or state.attributes.get("passive"):
            continue
        zones.append(
            {
                "id": "home" if state.entity_id == "zone.home" else state.entity_id.split(".", 1)[1],
                "name": state.name,
                "icon": state.attributes.get("icon")
                or ("mdi:home" if state.entity_id == "zone.home" else None),
                "latitude": float(lat),
                "longitude": float(lon),
                "radius": float(state.attributes.get("radius", 100)),
            }
        )
    return sorted(zones, key=lambda z: (z["id"] != "home", z["name"]))


def place_of(zones: list[dict[str, Any]], latitude: float | None, longitude: float | None) -> str | None:
    """Smallest zone containing a position (TRONITY geocoding gets some slack)."""
    if latitude is None or longitude is None:
        return None
    inside = [
        z
        for z in zones
        if distance_m(z["latitude"], z["longitude"], latitude, longitude) <= z["radius"] + GEOCODING_SLACK_M
    ]
    return min(inside, key=lambda z: z["radius"])["id"] if inside else None


def zone_place(zone_entity_id: str | None) -> str:
    """Place id of a zone entity (``zone.home`` → ``home``)."""
    if not zone_entity_id or zone_entity_id == "zone.home":
        return "home"
    return zone_entity_id.split(".", 1)[1]


def place_for_state(
    zones: list[dict[str, Any]], state: str | None, latitude: float | None, longitude: float | None
) -> str | None:
    """Place of a tracker state: the zone it names, else the zone around its coordinates."""
    if state:
        lowered = state.lower()
        if lowered == "home":
            return "home"
        for zone in zones:
            if lowered in (zone["id"].lower(), str(zone["name"]).lower()):
                return str(zone["id"])
    return place_of(zones, latitude, longitude)
