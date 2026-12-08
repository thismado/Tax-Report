"""Config flow (three short steps) and options flow (menu)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    CONF_ABSENCE_CALENDARS,
    CONF_BREAK_AUTO,
    CONF_BREAK_MINUTES_1,
    CONF_BREAK_MINUTES_2,
    CONF_BREAK_ROUND_UP,
    CONF_BREAK_THRESHOLD_1,
    CONF_BREAK_THRESHOLD_2,
    CONF_CAR_TRACKER,
    CONF_DAILY_TARGET_HOURS,
    CONF_DASHBOARD_PATH,
    CONF_DISTANCE_KM,
    CONF_EV_FACTOR,
    CONF_EVENING_ENABLED,
    CONF_EVENING_TIME,
    CONF_FORGOTTEN_HOURS,
    CONF_HOLIDAY_CALENDAR,
    CONF_KEYWORDS_FREE,
    CONF_KEYWORDS_SICK,
    CONF_KEYWORDS_VACATION,
    CONF_LAPTOP_ENTITY,
    CONF_LAPTOP_OFFLINE_MINUTES,
    CONF_LAPTOP_ONLINE_MINUTES,
    CONF_LIST_PRICE,
    CONF_NOTIFY_SERVICE,
    CONF_ODOMETER_SENSOR,
    CONF_OFFICE_ZONE,
    CONF_OFFICE_ZONE_DETECTION,
    CONF_PERSON,
    CONF_REMINDER_TIME,
    CONF_SUGGESTION_REMINDER_MINUTES,
    CONF_TAX_OVERRIDES,
    CONF_TRIP_CALENDAR,
    CONF_TRIP_DISTANCE_KM,
    CONF_TRIP_DISTANCE_RULE,
    CONF_TRIP_KEYWORD,
    CONF_TRIP_POSITION_SOURCE,
    CONF_WORKDAY_ENTITY,
    CONF_WORKDAYS,
    DEFAULT_OPTIONS,
    DOMAIN,
    POSITION_SOURCE_CAR,
    POSITION_SOURCE_PERSON,
    WEEKDAYS,
    Location,
    conf_actions_end,
    conf_actions_start,
)
from .logic.breaks import work_needed_for_target
from .logic.time_input import format_hhmm
from .settings import Settings
from .tax_params import OVERRIDABLE_FIELDS, default_parameters, get_tax_parameters

ACTION_DOMAINS = ["light", "switch", "scene", "script", "input_boolean", "fan"]
# Option keys must be valid translation keys ([a-z0-9_-]), hence "0_5" for 0.5
EV_FACTORS = ["1", "0_5", "0_25"]
CONF_TAX_YEAR = "tax_year"


# ---------------------------------------------------------------------------
# Selectors
# ---------------------------------------------------------------------------
def _entity(domain: str | list[str], multiple: bool = False) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain, multiple=multiple))


def _number(
    minimum: float, maximum: float, step: float, unit: str | None = None
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit is not None:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _select(
    options: list[str], key: str, multiple: bool = False, custom: bool = False
) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            multiple=multiple,
            custom_value=custom,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


_TIME = selector.TimeSelector()
_TEXT = selector.TextSelector()
_BOOL = selector.BooleanSelector()


def _notify_services(hass: HomeAssistant) -> list[str]:
    """Notify services of the companion app."""
    services = hass.services.async_services_for_domain("notify")
    return sorted(f"notify.{name}" for name in services if name.startswith("mobile_app_"))


# ---------------------------------------------------------------------------
# Schemas (shared by config and options flow)
# ---------------------------------------------------------------------------
def _person_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PERSON): _entity("person"),
            vol.Required(CONF_OFFICE_ZONE): _entity("zone"),
            vol.Required(CONF_DISTANCE_KM): _number(0, 500, 1, "km"),
        }
    )


def _notification_schema(hass: HomeAssistant, with_dashboard: bool) -> vol.Schema:
    schema: dict[Any, Any] = {
        vol.Required(CONF_NOTIFY_SERVICE): _select(
            _notify_services(hass), "notify_service", custom=True
        ),
        vol.Required(CONF_REMINDER_TIME): _TIME,
        vol.Required(CONF_FORGOTTEN_HOURS): _number(1, 24, 0.5, "h"),
        vol.Required(CONF_SUGGESTION_REMINDER_MINUTES): _number(0, 240, 5, "min"),
        vol.Required(CONF_EVENING_TIME): _TIME,
        vol.Required(CONF_EVENING_ENABLED): _BOOL,
    }
    if with_dashboard:
        schema[vol.Required(CONF_DASHBOARD_PATH)] = _TEXT
    return vol.Schema(schema)


def _workday_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_WORKDAYS): _select(list(WEEKDAYS), "weekday", multiple=True),
            vol.Optional(CONF_HOLIDAY_CALENDAR): _entity("calendar"),
            vol.Optional(CONF_ABSENCE_CALENDARS): _entity("calendar", multiple=True),
            vol.Optional(CONF_KEYWORDS_VACATION): _TEXT,
            vol.Optional(CONF_KEYWORDS_SICK): _TEXT,
            vol.Optional(CONF_KEYWORDS_FREE): _TEXT,
            vol.Optional(CONF_WORKDAY_ENTITY): _entity("binary_sensor"),
        }
    )


def _worktime_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_DAILY_TARGET_HOURS): _number(0, 12, 0.25, "h"),
            vol.Required(CONF_BREAK_AUTO): _BOOL,
            vol.Required(CONF_BREAK_THRESHOLD_1): _number(0, 24, 0.25, "h"),
            vol.Required(CONF_BREAK_MINUTES_1): _number(0, 120, 5, "min"),
            vol.Required(CONF_BREAK_THRESHOLD_2): _number(0, 24, 0.25, "h"),
            vol.Required(CONF_BREAK_MINUTES_2): _number(0, 120, 5, "min"),
            vol.Required(CONF_BREAK_ROUND_UP): _BOOL,
        }
    )


def _laptop_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_LAPTOP_ENTITY): _entity(["device_tracker", "binary_sensor"]),
            vol.Required(CONF_LAPTOP_ONLINE_MINUTES): _number(0, 60, 1, "min"),
            vol.Required(CONF_LAPTOP_OFFLINE_MINUTES): _number(0, 120, 1, "min"),
        }
    )


def _office_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_OFFICE_ZONE): _entity("zone"),
            vol.Required(CONF_OFFICE_ZONE_DETECTION): _BOOL,
        }
    )


def _trip_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_TRIP_CALENDAR): _entity("calendar"),
            vol.Optional(CONF_TRIP_KEYWORD): _TEXT,
            vol.Required(CONF_TRIP_DISTANCE_RULE): _BOOL,
            vol.Required(CONF_TRIP_DISTANCE_KM): _number(1, 1000, 1, "km"),
            vol.Required(CONF_TRIP_POSITION_SOURCE): _select(
                [POSITION_SOURCE_PERSON, POSITION_SOURCE_CAR], "position_source"
            ),
            vol.Optional(CONF_CAR_TRACKER): _entity("device_tracker"),
        }
    )


def _actions_schema() -> vol.Schema:
    schema: dict[Any, Any] = {}
    for location in Location:
        schema[vol.Optional(conf_actions_start(location))] = _entity(ACTION_DOMAINS, True)
        schema[vol.Optional(conf_actions_end(location))] = _entity(ACTION_DOMAINS, True)
    return vol.Schema(schema)


def _car_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_ODOMETER_SENSOR): _entity("sensor"),
            vol.Required(CONF_LIST_PRICE): _number(0, 500000, 1, "€"),
            vol.Required(CONF_EV_FACTOR): _select(EV_FACTORS, "ev_factor"),
        }
    )


def _tax_year_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required("home_office_rate"): _number(0, 100, 0.01, "€"),
            vol.Required("home_office_max_days"): _number(0, 366, 1),
            vol.Required("commute_rate_first_20_km"): _number(0, 5, 0.01, "€"),
            vol.Required("commute_rate_from_21_km"): _number(0, 5, 0.01, "€"),
            vol.Required("flat_rate_percent"): _number(0, 1, 0.001, "%"),
            vol.Required("single_trip_percent"): _number(0, 1, 0.001, "%"),
            vol.Required("single_trip_max_trips"): _number(0, 366, 1),
            vol.Required("car_months"): _number(0, 12, 1),
        }
    )


_INT_KEYS = {
    CONF_DISTANCE_KM,
    CONF_SUGGESTION_REMINDER_MINUTES,
    CONF_BREAK_MINUTES_1,
    CONF_BREAK_MINUTES_2,
    CONF_LAPTOP_ONLINE_MINUTES,
    CONF_LAPTOP_OFFLINE_MINUTES,
    CONF_TRIP_DISTANCE_KM,
}


def _apply(options: dict[str, Any], schema: vol.Schema, user_input: dict[str, Any]) -> None:
    """Copy a submitted form into the options; cleared optional fields are removed."""
    for key in schema.schema:
        name = str(key)
        if name not in user_input:
            options.pop(name, None)
            continue
        value = user_input[name]
        if name in _INT_KEYS and value is not None:
            value = int(value)
        options[name] = value


def _worktime_placeholders(options: dict[str, Any]) -> dict[str, str]:
    settings = Settings.from_options(options)
    needed = work_needed_for_target(settings.target_minutes, 0, settings.break_rule)
    return {"presence": format_hhmm(needed or 0)}


# ---------------------------------------------------------------------------
# Config flow
# ---------------------------------------------------------------------------
class ArbeitszeitConfigFlow(ConfigFlow, domain=DOMAIN):
    """Three short setup steps; everything else lives in the options."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise."""
        self._options: dict[str, Any] = dict(DEFAULT_OPTIONS)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: person and places."""
        schema = _person_schema()
        if user_input is not None:
            _apply(self._options, schema, user_input)
            return await self.async_step_notifications()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, self._options),
        )

    async def async_step_notifications(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: notifications."""
        schema = _notification_schema(self.hass, with_dashboard=False)
        if user_input is not None:
            _apply(self._options, schema, user_input)
            return await self.async_step_workday()
        suggested = dict(self._options)
        if not suggested.get(CONF_NOTIFY_SERVICE) and (services := _notify_services(self.hass)):
            suggested[CONF_NOTIFY_SERVICE] = services[0]
        return self.async_show_form(
            step_id="notifications",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
        )

    async def async_step_workday(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: working days and absences."""
        schema = _workday_schema()
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_WORKDAYS):
                errors[CONF_WORKDAYS] = "no_workdays"
            else:
                _apply(self._options, schema, user_input)
                return self.async_create_entry(title="Arbeitszeit", data={}, options=self._options)
        return self.async_show_form(
            step_id="workday",
            data_schema=self.add_suggested_values_to_schema(schema, self._options),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ArbeitszeitOptionsFlow:
        """Options flow."""
        return ArbeitszeitOptionsFlow()


# ---------------------------------------------------------------------------
# Options flow
# ---------------------------------------------------------------------------
class ArbeitszeitOptionsFlow(OptionsFlow):
    """Menu with one page per topic."""

    def __init__(self) -> None:
        """Initialise."""
        self._tax_year: int | None = None

    @property
    def _current(self) -> dict[str, Any]:
        return {**DEFAULT_OPTIONS, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "general",
                "workday",
                "worktime",
                "laptop",
                "office",
                "business_trip",
                "actions",
                "car",
                "tax",
            ],
        )

    async def _async_page(
        self,
        step_id: str,
        schema: vol.Schema,
        user_input: dict[str, Any] | None,
        placeholders: dict[str, str] | None = None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        if user_input is not None and not errors:
            options = self._current
            _apply(options, schema, user_input)
            return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input if user_input is not None else self._current
            ),
            description_placeholders=placeholders,
            errors=errors,
        )

    async def async_step_general(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """General settings and notifications."""
        schema = vol.Schema(
            {
                **_person_schema().schema,
                **_notification_schema(self.hass, with_dashboard=True).schema,
            }
        )
        return await self._async_page("general", schema, user_input)

    async def async_step_workday(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Working days and absences."""
        errors = (
            {CONF_WORKDAYS: "no_workdays"}
            if user_input is not None and not user_input.get(CONF_WORKDAYS)
            else None
        )
        return await self._async_page("workday", _workday_schema(), user_input, errors=errors)

    async def async_step_worktime(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Daily target and break deduction."""
        return await self._async_page(
            "worktime",
            _worktime_schema(),
            user_input,
            placeholders=_worktime_placeholders(self._current),
        )

    async def async_step_laptop(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Home office detection via the laptop."""
        live = "–"
        if (entity_id := self._current.get(CONF_LAPTOP_ENTITY)) and (
            state := self.hass.states.get(entity_id)
        ):
            since = dt_util.as_local(state.last_changed).strftime("%d.%m. %H:%M")
            live = f"{entity_id}: „{state.state}“ seit {since}"
        return await self._async_page(
            "laptop", _laptop_schema(), user_input, placeholders={"live": live}
        )

    async def async_step_office(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Office detection via the zone."""
        return await self._async_page("office", _office_schema(), user_input)

    async def async_step_business_trip(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Business trip detection."""
        return await self._async_page("business_trip", _trip_schema(), user_input)

    async def async_step_actions(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Actions per location."""
        return await self._async_page("actions", _actions_schema(), user_input)

    async def async_step_car(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Company car."""
        return await self._async_page("car", _car_schema(), user_input)

    async def async_step_tax(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Select the tax year."""
        year = dt_util.now().year
        years = [str(y) for y in (year - 1, year, year + 1)]
        if user_input is not None:
            self._tax_year = int(user_input[CONF_TAX_YEAR])
            return await self.async_step_tax_year()
        return self.async_show_form(
            step_id="tax",
            data_schema=vol.Schema(
                {vol.Required(CONF_TAX_YEAR, default=str(year)): _select(years, "tax_year")}
            ),
        )

    async def async_step_tax_year(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Tax parameters of the selected year."""
        year = self._tax_year or dt_util.now().year
        overrides: dict[str, dict[str, Any]] = {
            k: dict(v) for k, v in (self._current.get(CONF_TAX_OVERRIDES) or {}).items()
        }
        if user_input is not None:
            defaults = default_parameters(year)
            changed = {
                key: user_input[key]
                for key in OVERRIDABLE_FIELDS
                if key in user_input and float(user_input[key]) != float(getattr(defaults, key))
            }
            if changed:
                overrides[str(year)] = changed
            else:
                overrides.pop(str(year), None)
            options = self._current
            options[CONF_TAX_OVERRIDES] = overrides
            return self.async_create_entry(data=options)
        params = get_tax_parameters(year, overrides)
        values = {key: getattr(params, key) for key in OVERRIDABLE_FIELDS}
        return self.async_show_form(
            step_id="tax_year",
            data_schema=self.add_suggested_values_to_schema(_tax_year_schema(), values),
            description_placeholders={"year": str(year)},
        )
