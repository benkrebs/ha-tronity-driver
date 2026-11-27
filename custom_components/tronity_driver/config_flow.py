"""Config flow: account, options, charge points and vehicle mappings."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import probatio as vol
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_EMAIL, CONF_NAME, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    TronityAuth,
    TronityAuthError,
    TronityClient,
    TronityConnectionError,
    TronityError,
    TronityLoginFlowError,
    TronityMfaRequiredError,
    User,
    normalize_portal_url,
)
from .const import (
    CONF_API_URL,
    CONF_BACKFILL_DAYS,
    CONF_CHARGE_POINTS,
    CONF_CHARGING_ENTITY,
    CONF_CONTRACT_START,
    CONF_DEVIATION_KWH,
    CONF_DEVIATION_PERCENT,
    CONF_DEVICE_ID,
    CONF_ENERGY_ENTITY,
    CONF_INITIAL_SID,
    CONF_LOCATION_ENTITY,
    CONF_MAX_GAP,
    CONF_MIN_POWER,
    CONF_MIN_SESSION_KWH,
    CONF_PORTAL_URL,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_SCAN_INTERVAL,
    CONF_SOC_ENTITY,
    CONF_SYNC_INTERVAL,
    CONF_TOLERANCE,
    CONF_TRIGGER_SYNC,
    CONF_TRONITY_WAIT,
    CONF_VEHICLE_ID,
    CONF_VIN,
    CONF_ZONE,
    DEFAULT_OPTIONS,
    DEFAULT_PORTAL_URL,
    DOMAIN,
    LOGGER,
    OPTION_SECTIONS,
    SUBENTRY_CHARGE_POINT,
    SUBENTRY_VEHICLE,
)
from .data import TronityConfigEntry, charge_points, contract_start, vehicle_mappings
from .recorder_data import ENERGY_FACTORS

ADVANCED = "advanced"


def _slider(minimum: float, maximum: float, step: float, unit: str) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum, max=maximum, step=step, unit_of_measurement=unit, mode=NumberSelectorMode.SLIDER
        )
    )


OPTION_SELECTORS: dict[str, Any] = {
    CONF_SCAN_INTERVAL: _slider(10, 360, 5, "min"),
    CONF_TRIGGER_SYNC: BooleanSelector(),
    CONF_SYNC_INTERVAL: _slider(60, 1440, 30, "min"),
    CONF_DEVIATION_PERCENT: _slider(0, 50, 1, "%"),
    CONF_DEVIATION_KWH: _slider(0, 5, 0.1, "kWh"),
    CONF_TOLERANCE: _slider(0, 60, 1, "min"),
    CONF_TRONITY_WAIT: _slider(1, 72, 1, "h"),
    CONF_MIN_POWER: _slider(50, 3000, 50, "W"),
    CONF_MAX_GAP: _slider(5, 120, 5, "min"),
    CONF_MIN_SESSION_KWH: _slider(0.1, 5, 0.1, "kWh"),
    CONF_BACKFILL_DAYS: _slider(7, 400, 1, "d"),
}


async def _validate(
    hass: HomeAssistant, email: str, password: str, portal_url: str, api_url: str | None
) -> tuple[User, str | None]:
    """Log in and return the user and the new session cookie."""
    auth = TronityAuth(
        async_get_clientsession(hass),
        email,
        password,
        portal_url,
        api_url or None,
        language=(hass.config.language or "de")[:2],
    )
    user = await TronityClient(auth).get_user()
    return user, auth.sid


def _error_key(err: Exception) -> str:
    if isinstance(err, TronityMfaRequiredError):
        return "mfa_required"
    if isinstance(err, TronityAuthError):
        return "invalid_auth"
    if isinstance(err, TronityLoginFlowError):
        return "login_flow_changed"
    if isinstance(err, TronityConnectionError):
        return "cannot_connect"
    return "unknown"


def _account_schema(defaults: Mapping[str, Any], *, email: bool = True) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if email:
        fields[vol.Required(CONF_EMAIL, default=defaults.get(CONF_EMAIL, ""))] = TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        )
    fields[vol.Required(CONF_PASSWORD)] = TextSelector(
        TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
    )
    fields[vol.Required(CONF_PORTAL_URL, default=defaults.get(CONF_PORTAL_URL, DEFAULT_PORTAL_URL))] = (
        TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
    )
    fields[vol.Required(ADVANCED)] = section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_API_URL, description={"suggested_value": defaults.get(CONF_API_URL)}
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
            }
        ),
        {"collapsed": True},
    )
    return vol.Schema(fields)


class TronityConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a TRONITY Driver account."""

    VERSION = 1

    async def _async_login(
        self, user_input: dict[str, Any], email: str
    ) -> tuple[User | None, str | None, dict[str, str], dict[str, Any]]:
        errors: dict[str, str] = {}
        api_url = (user_input.get(ADVANCED) or {}).get(CONF_API_URL) or None
        try:
            portal_url = normalize_portal_url(user_input[CONF_PORTAL_URL])
            if api_url:
                api_url = api_url.rstrip("/")
        except ValueError:
            return None, None, {CONF_PORTAL_URL: "invalid_url"}, {}
        data = {
            CONF_EMAIL: email,
            CONF_PASSWORD: user_input[CONF_PASSWORD],
            CONF_PORTAL_URL: portal_url,
            CONF_API_URL: api_url,
        }
        try:
            user, sid = await _validate(self.hass, email, user_input[CONF_PASSWORD], portal_url, api_url)
        except TronityError as err:
            errors["base"] = _error_key(err)
            return None, None, errors, data
        except Exception:
            LOGGER.exception("Unexpected error during login")
            errors["base"] = "unknown"
            return None, None, errors, data
        return user, sid, errors, data

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the portal credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            user, sid, errors, data = await self._async_login(user_input, email)
            if user is not None:
                await self.async_set_unique_id(user.id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=email, data={**data, CONF_INITIAL_SID: sid}, options=dict(DEFAULT_OPTIONS)
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_account_schema({}), user_input or {}),
            errors=errors,
            description_placeholders={"portal": DEFAULT_PORTAL_URL},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start re-authentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user, sid, errors, data = await self._async_login(
                {
                    **user_input,
                    CONF_PORTAL_URL: entry.data[CONF_PORTAL_URL],
                    ADVANCED: {CONF_API_URL: entry.data.get(CONF_API_URL)},
                },
                entry.data[CONF_EMAIL],
            )
            if user is not None:
                await self.async_set_unique_id(user.id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self._finish(entry, {**data, CONF_INITIAL_SID: sid})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
            description_placeholders={"email": entry.data[CONF_EMAIL]},
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change password or portal URL."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user, sid, errors, data = await self._async_login(user_input, entry.data[CONF_EMAIL])
            if user is not None:
                await self.async_set_unique_id(user.id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self._finish(entry, {**data, CONF_INITIAL_SID: sid})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_account_schema(entry.data, email=False),
            errors=errors,
            description_placeholders={"email": entry.data[CONF_EMAIL]},
        )

    def _finish(self, entry: ConfigEntry, data_updates: dict[str, Any]) -> ConfigFlowResult:
        """Store new account data; a loaded entry reloads through its update listener."""
        if entry.update_listeners:
            reason = "reauth_successful" if self.source == SOURCE_REAUTH else "reconfigure_successful"
            return self.async_update_and_abort(entry, data_updates=data_updates, reason=reason)
        return self.async_update_reload_and_abort(entry, data_updates=data_updates)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> TronityOptionsFlow:
        """Options flow."""
        return TronityOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Charge points and vehicle mappings."""
        return {
            SUBENTRY_CHARGE_POINT: ChargePointSubentryFlow,
            SUBENTRY_VEHICLE: VehicleSubentryFlow,
        }


class TronityOptionsFlow(OptionsFlow):
    """Polling, reconciliation thresholds and session detection (sliders)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show all options grouped in sections."""
        if user_input is not None:
            flat: dict[str, Any] = {}
            for values in user_input.values():
                flat.update(values)
            if not flat.get(CONF_CONTRACT_START):
                flat.pop(CONF_CONTRACT_START, None)  # default: day of the first TRONITY charge
            return self.async_create_entry(data=flat)
        current = {**DEFAULT_OPTIONS, **self.config_entry.options}
        sections: dict[Any, Any] = {}
        for name, keys in OPTION_SECTIONS.items():
            fields: dict[Any, Any] = {}
            if name == "reconciliation":
                fields[
                    vol.Optional(CONF_CONTRACT_START, description={"suggested_value": self._contract_start()})
                ] = DateSelector()
            fields.update({vol.Required(key, default=current[key]): OPTION_SELECTORS[key] for key in keys})
            sections[vol.Required(name)] = section(vol.Schema(fields), {"collapsed": name == "detection"})
        return self.async_show_form(step_id="init", data_schema=vol.Schema(sections))

    def _contract_start(self) -> str | None:
        """Configured contract start, else the day of the first TRONITY charge."""
        entry = self.config_entry
        configured = entry.options.get(CONF_CONTRACT_START)
        if configured:
            return str(configured)
        data = entry.runtime_data.coordinator.data if entry.state is ConfigEntryState.LOADED else None
        start = contract_start(entry, data)
        return start.date().isoformat() if start else None


def _price_value(value: Any) -> float | None:
    return None if value in (None, "") else float(value)


class ChargePointSubentryFlow(ConfigSubentryFlow):
    """Energy source at home (Shelly, wallbox, sub-meter …)."""

    def _schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_NAME): TextSelector(),
                vol.Required(CONF_ENERGY_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain="sensor", device_class="energy")
                ),
                vol.Optional(CONF_POWER_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain="sensor", device_class="power")
                ),
                vol.Required(CONF_ZONE, default="zone.home"): EntitySelector(
                    EntitySelectorConfig(domain="zone")
                ),
                vol.Optional(CONF_PRICE_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=["sensor", "input_number", "number"])
                ),
                vol.Optional(CONF_PRICE_FIXED): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=5, step=0.001, mode=NumberSelectorMode.BOX, unit_of_measurement="/kWh"
                    )
                ),
            }
        )

    def _check(self, user_input: dict[str, Any], current_id: str | None) -> dict[str, str]:
        errors: dict[str, str] = {}
        energy = user_input[CONF_ENERGY_ENTITY]
        state = self.hass.states.get(energy)
        unit = state.attributes.get("unit_of_measurement") if state else None
        if unit not in ENERGY_FACTORS:
            errors[CONF_ENERGY_ENTITY] = "invalid_energy_unit"
        if user_input.get(CONF_PRICE_ENTITY) and _price_value(user_input.get(CONF_PRICE_FIXED)) is not None:
            errors["base"] = "price_conflict"
        for sub in charge_points(self._get_entry()).values():
            if sub.subentry_id != current_id and sub.data.get(CONF_ENERGY_ENTITY) == energy:
                errors[CONF_ENERGY_ENTITY] = "already_configured"
        return errors

    @staticmethod
    def _data(user_input: dict[str, Any]) -> dict[str, Any]:
        return {
            CONF_ENERGY_ENTITY: user_input[CONF_ENERGY_ENTITY],
            CONF_POWER_ENTITY: user_input.get(CONF_POWER_ENTITY) or None,
            CONF_ZONE: user_input.get(CONF_ZONE) or "zone.home",
            CONF_PRICE_ENTITY: user_input.get(CONF_PRICE_ENTITY) or None,
            CONF_PRICE_FIXED: _price_value(user_input.get(CONF_PRICE_FIXED)),
        }

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a charge point."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._check(user_input, None)
            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=self._data(user_input),
                    unique_id=user_input[CONF_ENERGY_ENTITY],
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(self._schema(), user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Change a charge point."""
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._check(user_input, subentry.subentry_id)
            if not errors:
                return self.async_update_and_abort(
                    self._get_entry(),
                    subentry,
                    title=user_input[CONF_NAME],
                    data=self._data(user_input),
                    unique_id=user_input[CONF_ENERGY_ENTITY],
                )
        suggested = {CONF_NAME: subentry.title, **{k: v for k, v in subentry.data.items() if v is not None}}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(self._schema(), user_input or suggested),
            errors=errors,
        )


class VehicleSubentryFlow(ConfigSubentryFlow):
    """Map a TRONITY vehicle to its Home Assistant vehicle entities."""

    _vehicle_id: str | None = None
    _device_id: str | None = None

    async def _guard(
        self, step: Callable[[dict[str, Any] | None], Awaitable[SubentryFlowResult]], user_input: Any
    ) -> SubentryFlowResult:
        """Show an abort with a log entry instead of an HTTP 500 on unexpected errors."""
        try:
            return await step(user_input)
        except Exception:
            LOGGER.exception("Vehicle mapping flow failed")
            return self.async_abort(reason="unknown")

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Choose the TRONITY vehicle and (optionally) its Home Assistant device."""
        return await self._guard(self._step_user, user_input)

    async def async_step_signals(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Choose the entities describing the vehicle."""
        return await self._guard(self._step_signals, user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Change device and entities of a mapped vehicle."""
        return await self._guard(self._step_reconfigure, user_input)

    def _runtime_entry(self) -> TronityConfigEntry | None:
        entry: TronityConfigEntry = self._get_entry()
        if entry.state is not ConfigEntryState.LOADED or entry.runtime_data.coordinator.data is None:
            return None
        return entry

    def _suggest_device(self, vin: str) -> str | None:
        """Device of another integration that carries the VIN (best effort, never raises)."""
        try:
            for device in dr.async_get(self.hass).devices:
                parts = [str(part) for ident in device.identifiers for part in ident]
                if DOMAIN in {str(ident[0]) for ident in device.identifiers if ident}:
                    continue
                if device.serial_number == vin or any(vin in part for part in parts):
                    device_id: str = device.id
                    return device_id
        except Exception:
            LOGGER.exception("Could not search the device registry for VIN %s", vin)
        return None

    def _suggest_entities(self, device_id: str | None) -> dict[str, str]:
        """Pick SoC, location and charging entities of the HA vehicle device (never raises)."""
        if not device_id:
            return {}
        try:
            return self._entities_of(device_id)
        except Exception:
            LOGGER.exception("Could not read the entities of device %s", device_id)
            return {}

    def _entities_of(self, device_id: str) -> dict[str, str]:
        suggestions: dict[str, str] = {}
        for entity in er.async_entries_for_device(er.async_get(self.hass), device_id):
            device_class = entity.device_class or entity.original_device_class
            name = entity.entity_id.lower()
            if entity.domain == "device_tracker":
                suggestions.setdefault(CONF_LOCATION_ENTITY, entity.entity_id)
            elif entity.domain == "sensor" and device_class == "battery":
                suggestions.setdefault(CONF_SOC_ENTITY, entity.entity_id)
            elif (entity.domain == "binary_sensor" and device_class == "battery_charging") or (
                entity.domain == "sensor" and "charging_status" in name
            ):
                suggestions.setdefault(CONF_CHARGING_ENTITY, entity.entity_id)
        return suggestions

    def _signals_schema(self, *, with_device: bool) -> vol.Schema:
        entry = self._get_entry()
        cp_options = [
            SelectOptionDict(value=cp_id, label=sub.title) for cp_id, sub in charge_points(entry).items()
        ]
        fields: dict[Any, Any] = {}
        if with_device:
            fields[vol.Optional(CONF_DEVICE_ID)] = DeviceSelector(DeviceSelectorConfig())
        fields.update(
            {
                vol.Optional(CONF_SOC_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain="sensor", device_class="battery")
                ),
                vol.Optional(CONF_LOCATION_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=["device_tracker", "person"])
                ),
                vol.Optional(CONF_CHARGING_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=["binary_sensor", "sensor"])
                ),
                vol.Optional(CONF_CHARGE_POINTS): SelectSelector(
                    SelectSelectorConfig(options=cp_options, multiple=True, mode=SelectSelectorMode.LIST)
                ),
            }
        )
        return vol.Schema(fields)

    @staticmethod
    def _signal_data(user_input: dict[str, Any]) -> dict[str, Any]:
        return {
            CONF_SOC_ENTITY: user_input.get(CONF_SOC_ENTITY) or None,
            CONF_LOCATION_ENTITY: user_input.get(CONF_LOCATION_ENTITY) or None,
            CONF_CHARGING_ENTITY: user_input.get(CONF_CHARGING_ENTITY) or None,
            CONF_CHARGE_POINTS: list(user_input.get(CONF_CHARGE_POINTS) or []),
        }

    async def _step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Choose the TRONITY vehicle and (optionally) its Home Assistant device."""
        entry = self._runtime_entry()
        if entry is None:
            return self.async_abort(reason="entry_not_loaded")
        data = entry.runtime_data.coordinator.data
        mapped = set(vehicle_mappings(entry))
        free = [v for v in data.vehicles.values() if v.id not in mapped and v.id not in data.retired]
        if not free:
            return self.async_abort(reason="no_vehicles")
        if user_input is not None:
            self._vehicle_id = user_input[CONF_VEHICLE_ID]
            self._device_id = user_input.get(CONF_DEVICE_ID) or None
            return await self._step_signals()
        schema = vol.Schema(
            {
                vol.Required(CONF_VEHICLE_ID, default=free[0].id): SelectSelector(
                    SelectSelectorConfig(
                        options=[SelectOptionDict(value=v.id, label=f"{v.name} ({v.vin})") for v in free],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_DEVICE_ID): DeviceSelector(DeviceSelectorConfig()),
            }
        )
        suggested_device = self._suggest_device(free[0].vin)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_DEVICE_ID: suggested_device} if suggested_device else {}
            ),
        )

    async def _step_signals(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Choose the entities describing the vehicle (suggested from its device)."""
        entry = self._runtime_entry()
        if entry is None:
            return self.async_abort(reason="entry_not_loaded")
        vehicle = entry.runtime_data.coordinator.data.vehicles[self._vehicle_id or ""]
        if user_input is not None:
            return self.async_create_entry(
                title=f"{vehicle.name} ({vehicle.vin})",
                data={
                    CONF_VEHICLE_ID: vehicle.id,
                    CONF_VIN: vehicle.vin,
                    CONF_DEVICE_ID: self._device_id,
                    **self._signal_data(user_input),
                },
                unique_id=vehicle.vin,
            )
        # no pre-selection: an empty selection means every charge point, also ones added later
        suggested = self._suggest_entities(self._device_id)
        return self.async_show_form(
            step_id="signals",
            data_schema=self.add_suggested_values_to_schema(
                self._signals_schema(with_device=False), suggested
            ),
            description_placeholders={"vehicle": vehicle.name},
        )

    async def _step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Change device and entities of a mapped vehicle."""
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            return self.async_update_and_abort(
                self._get_entry(),
                subentry,
                data_updates={
                    CONF_DEVICE_ID: user_input.get(CONF_DEVICE_ID) or None,
                    **self._signal_data(user_input),
                },
            )
        suggested = {k: v for k, v in subentry.data.items() if v not in (None, [])}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                self._signals_schema(with_device=True), suggested
            ),
            description_placeholders={"vehicle": subentry.title},
        )
