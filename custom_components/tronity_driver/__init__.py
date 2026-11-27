"""The TRONITY Driver integration."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.typing import ConfigType

from .api import TronityAuth, TronityClient
from .const import (
    CONF_API_URL,
    CONF_CHARGE_POINTS,
    CONF_INITIAL_SID,
    CONF_PORTAL_URL,
    CONF_VIN,
    DEFAULT_PORTAL_URL,
    DOMAIN,
    RECON_ENTITY_KEYS,
)
from .coordinator import TronityCoordinator
from .dashboard import async_setup_websocket
from .data import (
    TronityConfigEntry,
    TronityRuntimeData,
    TronityStore,
    allowed_charge_points,
    charge_points,
    options,
    vehicle_mappings,
)
from .live import ChargePointTracker
from .reconciliation import ReconciliationCoordinator
from .services import async_setup_services

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.EVENT, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SESSION_END_DELAY = 60
CARD_FILE = "tronity-driver-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"
CARD_VERSION = "0.5.1"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register actions, websocket API and the dashboard card."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    await _async_register_card(hass)
    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the dashboard card and load it in every dashboard."""
    if hass.http is None:
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(Path(__file__).parent / "frontend" / CARD_FILE), True)]
    )
    if "frontend" in hass.config.components:
        add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")


async def async_setup_entry(hass: HomeAssistant, entry: TronityConfigEntry) -> bool:
    """Set up a TRONITY account."""
    store = TronityStore(hass, entry.entry_id)
    await store.async_load()
    auth = TronityAuth(
        async_get_clientsession(hass),
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
        entry.data.get(CONF_PORTAL_URL, DEFAULT_PORTAL_URL),
        entry.data.get(CONF_API_URL) or None,
        sid=store.sid or entry.data.get(CONF_INITIAL_SID),
        language=(hass.config.language or "de")[:2],
        on_sid_change=store.set_sid,
    )
    client = TronityClient(auth)
    coordinator = TronityCoordinator(hass, entry, client, store)
    reconciliation = ReconciliationCoordinator(hass, entry, store)
    runtime = TronityRuntimeData(
        client=client, store=store, coordinator=coordinator, reconciliation=reconciliation
    )
    entry.runtime_data = runtime
    await coordinator.async_config_entry_first_refresh()

    pending: list[CALLBACK_TYPE] = []

    async def _reconcile_later(_: datetime) -> None:
        await reconciliation.async_request_refresh()

    @callback
    def cancel_pending() -> None:
        while pending:
            pending.pop()()

    @callback
    def session_ended() -> None:
        """Reconcile shortly after a live session ended."""
        cancel_pending()
        pending.append(async_call_later(hass, SESSION_END_DELAY, _reconcile_later))

    @callback
    def portal_updated() -> None:
        hass.async_create_task(reconciliation.async_request_refresh())

    entry.async_on_unload(cancel_pending)

    opts = options(entry)
    _migrate_charge_point_selection(hass, entry, store)
    mappings = vehicle_mappings(entry)
    _remove_stale_recon_entities(hass, entry, {m.data[CONF_VIN] for m in mappings.values()})
    for cp_id, subentry in charge_points(entry).items():
        allowed = {
            vid: mapping
            for vid, mapping in mappings.items()
            if cp_id in allowed_charge_points(entry, mapping)
        }
        tracker = ChargePointTracker(hass, subentry, opts, allowed, session_ended)
        tracker.async_start()
        entry.async_on_unload(tracker.async_stop)
        runtime.trackers[cp_id] = tracker

    entry.async_on_unload(coordinator.async_add_listener(portal_updated))
    entry.async_create_background_task(
        hass, reconciliation.async_refresh(), f"{DOMAIN} initial reconciliation"
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


@callback
def _migrate_charge_point_selection(
    hass: HomeAssistant, entry: TronityConfigEntry, store: TronityStore
) -> None:
    """Vehicles that may use every charge point also use charge points added later (e.g. a wallbox).

    Older versions pre-selected all charge points in the vehicle mapping, which locked out charge
    points added afterwards; an empty selection now means "all".
    """
    done: list[str] = store.data.setdefault("migrations", [])
    if "all_charge_points" in done:
        return
    existing = set(charge_points(entry))
    for subentry in vehicle_mappings(entry).values():
        chosen = set(subentry.data.get(CONF_CHARGE_POINTS) or [])
        if chosen and existing and existing <= chosen:
            hass.config_entries.async_update_subentry(
                entry, subentry, data={**subentry.data, CONF_CHARGE_POINTS: []}
            )
    done.append("all_charge_points")
    store.save()


@callback
def _remove_stale_recon_entities(hass: HomeAssistant, entry: TronityConfigEntry, vins: set[str]) -> None:
    """Drop reconciliation entities of vehicles that are no longer mapped."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        vin, _, key = entity.unique_id.partition("_")
        if key in RECON_ENTITY_KEYS and vin not in vins:
            registry.async_remove(entity.entity_id)


async def _async_update_listener(hass: HomeAssistant, entry: TronityConfigEntry) -> None:
    """Reload after options or subentries changed."""
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: TronityConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.store.async_flush()
        await entry.runtime_data.client.close()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: TronityConfigEntry) -> None:
    """Delete stored data when the entry is removed."""
    await TronityStore(hass, entry.entry_id).async_remove()


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: TronityConfigEntry, device: DeviceEntry
) -> bool:
    """Allow removing devices of vehicles/charge points that no longer exist."""
    data = entry.runtime_data.coordinator.data
    # vehicles that left the portal may be removed by the user (their data stays in the store)
    vins = {v.vin for v in data.vehicles.values() if v.id not in data.retired} if data else set()
    for domain, identifier in device.identifiers:
        if domain != DOMAIN:
            continue
        if identifier.startswith("cp_"):
            return identifier[3:] not in entry.subentries
        return identifier not in vins
    return True
