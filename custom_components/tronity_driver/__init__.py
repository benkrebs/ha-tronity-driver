"""The TRONITY Driver integration."""

from __future__ import annotations

from datetime import datetime

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.typing import ConfigType

from tronity_driver import TronityAuth, TronityClient

from .const import (
    CONF_API_URL,
    CONF_INITIAL_SID,
    CONF_PORTAL_URL,
    CONF_VIN,
    DEFAULT_PORTAL_URL,
    DOMAIN,
    RECON_ENTITY_KEYS,
)
from .coordinator import TronityCoordinator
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


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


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
    vins = {v.vin for v in data.vehicles.values()} if data else set()
    for domain, identifier in device.identifiers:
        if domain != DOMAIN:
            continue
        if identifier.startswith("cp_"):
            return identifier[3:] not in entry.subentries
        return identifier not in vins
    return True
