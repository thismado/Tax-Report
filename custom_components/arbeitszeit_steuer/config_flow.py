"""Config flow (three short steps) and options flow (five pages with sections)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    CONF_ABSENCE_CALENDARS,
    CONF_ANNUAL_DAYS_OFF,
    CONF_BREAK_AUTO,
    CONF_BREAK_MINUTES_1,
    CONF_BREAK_MINUTES_2,
    CONF_BREAK_ROUND_UP,
    CONF_BREAK_THRESHOLD_1,
    CONF_BREAK_THRESHOLD_2,
    CONF_CAR_ADDRESS_SENSOR,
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
    CONF_TRIP_BREAKFAST,
    CONF_TRIP_CALENDAR,
    CONF_TRIP_DISTANCE_KM,
    CONF_TRIP_DISTANCE_RULE,
    CONF_TRIP_KEYWORD,
    CONF_TRIP_POSITION_SOURCE,
    CONF_TRIP_REIMBURSEMENT,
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
from .dashboard import DASHBOARD_URL_PATH, SETTINGS_VIEW_PATH
from .logic.breaks import work_needed_for_target
from .logic.days_off import KNOWN_DAYS, normalize_days_off, parse_day_off
from .logic.time_input import format_hhmm
from .settings import Settings
from .tax_params import OVERRIDABLE_FIELDS, default_parameters, get_tax_parameters

ACTION_DOMAINS = ["light", "switch", "scene", "script", "input_boolean", "fan"]
# Option keys must be valid translation keys ([a-z0-9_-]), hence "0_5" for 0.5
EV_FACTORS = ["1", "0_5", "0_25"]
TRIP_REIMBURSEMENTS = ["full", "none"]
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


def notify_services(hass: HomeAssistant) -> list[str]:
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


def _person_options_schema() -> vol.Schema:
    # the office zone is set with its detection
    return vol.Schema(
        {
            vol.Required(CONF_PERSON): _entity("person"),
            vol.Required(CONF_DISTANCE_KM): _number(0, 500, 1, "km"),
        }
    )


def _notification_schema(hass: HomeAssistant) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NOTIFY_SERVICE): _select(
                notify_services(hass), "notify_service", custom=True
            ),
            vol.Required(CONF_REMINDER_TIME): _TIME,
            vol.Required(CONF_FORGOTTEN_HOURS): _number(1, 24, 0.5, "h"),
            vol.Required(CONF_SUGGESTION_REMINDER_MINUTES): _number(0, 240, 5, "min"),
            vol.Required(CONF_EVENING_TIME): _TIME,
            vol.Required(CONF_EVENING_ENABLED): _BOOL,
        }
    )


def _dashboard_schema() -> vol.Schema:
    return vol.Schema({vol.Required(CONF_DASHBOARD_PATH): _TEXT})


def _workdays_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_WORKDAYS): _select(list(WEEKDAYS), "weekday", multiple=True),
            vol.Optional(CONF_WORKDAY_ENTITY): _entity("binary_sensor"),
        }
    )


def _absence_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_HOLIDAY_CALENDAR): _entity("calendar"),
            vol.Optional(CONF_ANNUAL_DAYS_OFF): _select(
                list(KNOWN_DAYS), "annual_days_off", multiple=True, custom=True
            ),
            vol.Optional(CONF_ABSENCE_CALENDARS): _entity("calendar", multiple=True),
            vol.Optional(CONF_KEYWORDS_VACATION): _TEXT,
            vol.Optional(CONF_KEYWORDS_SICK): _TEXT,
            vol.Optional(CONF_KEYWORDS_FREE): _TEXT,
        }
    )


def _workday_schema() -> vol.Schema:
    """Working days and absences in one step (setup)."""
    return vol.Schema({**_workdays_schema().schema, **_absence_schema().schema})


def worktime_schema() -> vol.Schema:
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
        }
    )


def _location_actions_schema(location: Location) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(conf_actions_start(location)): _entity(ACTION_DOMAINS, True),
            vol.Optional(conf_actions_end(location)): _entity(ACTION_DOMAINS, True),
        }
    )


def _car_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_CAR_TRACKER): _entity("device_tracker"),
            vol.Optional(CONF_ODOMETER_SENSOR): _entity("sensor"),
            vol.Optional(CONF_CAR_ADDRESS_SENSOR): _entity("sensor"),
            vol.Required(CONF_LIST_PRICE): _number(0, 500000, 1, "€"),
            vol.Required(CONF_EV_FACTOR): _select(EV_FACTORS, "ev_factor"),
        }
    )


def _travel_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_TRIP_REIMBURSEMENT): _select(
                TRIP_REIMBURSEMENTS, "trip_reimbursement"
            ),
            vol.Required(CONF_TRIP_BREAKFAST): _BOOL,
        }
    )


def _tax_select_schema() -> vol.Schema:
    year = dt_util.now().year
    years = [str(y) for y in (year - 1, year, year + 1)]
    return vol.Schema({vol.Optional(CONF_TAX_YEAR): _select(years, "tax_year")})


def tax_year_schema() -> vol.Schema:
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
            vol.Required("meal_allowance_partial"): _number(0, 200, 0.01, "€"),
            vol.Required("meal_allowance_full"): _number(0, 200, 0.01, "€"),
            vol.Required("meal_min_hours"): _number(0, 24, 0.25, "h"),
            vol.Required("meal_cut_breakfast_percent"): _number(0, 100, 1, "%"),
            vol.Required("meal_cut_main_percent"): _number(0, 100, 1, "%"),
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
        if name == CONF_ANNUAL_DAYS_OFF:
            value = normalize_days_off(value or [])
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
        schema = _notification_schema(self.hass)
        if user_input is not None:
            _apply(self._options, schema, user_input)
            return await self.async_step_workday()
        suggested = dict(self._options)
        if not suggested.get(CONF_NOTIFY_SERVICE) and (services := notify_services(self.hass)):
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
            errors = check_section("workdays", user_input) or check_section("absence", user_input)
            if not errors:
                _apply(self._options, schema, user_input)
                return self.async_create_entry(title="Arbeitszeit", data={}, options=self._options)
        return self.async_show_form(
            step_id="workday",
            data_schema=self.add_suggested_values_to_schema(
                schema, {**self._options, **(user_input or {})}
            ),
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
@dataclass(frozen=True, slots=True)
class _Section:
    """A collapsible section of an options page."""

    key: str
    schema: Callable[[HomeAssistant], vol.Schema]
    collapsed: bool = True
    store: bool = True  # False: only steers the flow, not saved in the options


# Five pages with sections; the options themselves stay flat
PAGES: Final[dict[str, tuple[_Section, ...]]] = {
    "general": (
        _Section("person", lambda _: _person_options_schema(), collapsed=False),
        _Section("notifications", _notification_schema),
        _Section("dashboard", lambda _: _dashboard_schema()),
    ),
    "worktime": (
        _Section("target", lambda _: worktime_schema(), collapsed=False),
        _Section("workdays", lambda _: _workdays_schema()),
        _Section("absence", lambda _: _absence_schema()),
    ),
    "detection": (
        _Section("laptop", lambda _: _laptop_schema(), collapsed=False),
        _Section("office", lambda _: _office_schema()),
        _Section("business_trip", lambda _: _trip_schema()),
    ),
    "car_tax": (
        _Section("car", lambda _: _car_schema(), collapsed=False),
        _Section("travel", lambda _: _travel_schema()),
        _Section("tax", lambda _: _tax_select_schema(), store=False),
    ),
    "actions": tuple(
        _Section(location.value, lambda _, loc=location: _location_actions_schema(loc))
        for location in Location
    ),
}


# ---------------------------------------------------------------------------
# Validation (shared by the options flow and the settings page)
# ---------------------------------------------------------------------------
def find_section(page: str, key: str) -> _Section | None:
    """The stored section ``key`` of ``page``."""
    for item in PAGES.get(page, ()):
        if item.key == key and item.store:
            return item
    return None


def check_section(key: str, values: Mapping[str, Any]) -> dict[str, str]:
    """Checks beyond the schema of a section: field → error key."""
    if key == "workdays" and not values.get(CONF_WORKDAYS):
        return {CONF_WORKDAYS: "no_workdays"}
    if key == "absence" and any(
        parse_day_off(value) is None for value in values.get(CONF_ANNUAL_DAYS_OFF) or []
    ):
        return {CONF_ANNUAL_DAYS_OFF: "invalid_day_off"}
    return {}


def _schema_errors(schema: vol.Schema, values: dict[str, Any]) -> tuple[dict[str, Any], dict]:
    try:
        return schema(values), {}
    except vol.Invalid as err:
        errors: dict[str, str] = {}
        for error in err.errors if isinstance(err, vol.MultipleInvalid) else [err]:
            field = str(error.path[0]) if error.path else "base"
            errors.setdefault(field, "invalid_value")
        return values, errors


def _cleaned(values: Mapping[str, Any]) -> dict[str, Any]:
    """Drop cleared fields (``None`` or empty text)."""
    return {k: v for k, v in values.items() if v is not None and v != ""}


def validate_section(
    hass: HomeAssistant,
    page: str,
    key: str,
    values: Mapping[str, Any],
    options: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate the complete values of a section.

    Returns the new options, or the unchanged options and the errors per field.
    """
    item = find_section(page, key)
    if item is None:
        return dict(options), {"base": "unknown_section"}
    schema = item.schema(hass)
    validated, errors = _schema_errors(schema, _cleaned(values))
    errors = errors or check_section(key, validated)
    if errors:
        return dict(options), errors
    new = dict(options)
    _apply(new, schema, validated)
    return new, {}


def tax_year_values(options: Mapping[str, Any], year: int) -> dict[str, Any]:
    """Tax parameters of ``year`` with the user's changes."""
    params = get_tax_parameters(year, options.get(CONF_TAX_OVERRIDES) or {})
    return {key: getattr(params, key) for key in OVERRIDABLE_FIELDS}


def apply_tax_year(
    options: Mapping[str, Any], year: int, values: Mapping[str, Any]
) -> dict[str, Any]:
    """Options with the tax parameters of ``year``; only differences are stored."""
    overrides: dict[str, dict[str, Any]] = {
        k: dict(v) for k, v in (options.get(CONF_TAX_OVERRIDES) or {}).items()
    }
    defaults = default_parameters(year)
    changed = {
        key: values[key]
        for key in OVERRIDABLE_FIELDS
        if key in values and float(values[key]) != float(getattr(defaults, key))
    }
    if changed:
        overrides[str(year)] = changed
    else:
        overrides.pop(str(year), None)
    return {**options, CONF_TAX_OVERRIDES: overrides}


def validate_tax_year(
    options: Mapping[str, Any], year: int, values: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate the complete tax parameters of ``year`` (see ``validate_section``)."""
    validated, errors = _schema_errors(tax_year_schema(), _cleaned(values))
    if errors:
        return dict(options), errors
    return apply_tax_year(options, year, validated), {}


class ArbeitszeitOptionsFlow(OptionsFlow):
    """Menu with five pages; each page has collapsible sections."""

    def __init__(self) -> None:
        """Initialise."""
        self._tax_year: int | None = None
        self._pending: dict[str, Any] | None = None

    @property
    def _current(self) -> dict[str, Any]:
        return {**DEFAULT_OPTIONS, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menu, with a link to the settings page of the dashboard."""
        return self.async_show_menu(
            step_id="init",
            menu_options=list(PAGES),
            description_placeholders={
                "settings_url": f"/{DASHBOARD_URL_PATH}/{SETTINGS_VIEW_PATH}"
            },
        )

    def _page_schema(self, step_id: str) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(item.key): section(
                    item.schema(self.hass), {"collapsed": item.collapsed}
                )
                for item in PAGES[step_id]
            }
        )

    def _page_options(self, step_id: str, user_input: dict[str, Any]) -> dict[str, Any]:
        """Current options with the submitted sections applied (flattened)."""
        options = self._current
        for item in PAGES[step_id]:
            if item.store:
                _apply(options, item.schema(self.hass), user_input.get(item.key) or {})
        return options

    def _page_errors(self, step_id: str, user_input: dict[str, Any]) -> dict[str, str]:
        """Errors of the checks beyond the schema (shown at the top of the page)."""
        for item in PAGES[step_id]:
            if errors := check_section(item.key, user_input.get(item.key) or {}):
                return {"base": next(iter(errors.values()))}
        return {}

    def _show_page(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        placeholders: dict[str, str] | None = None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        current = self._current
        suggested = {item.key: (user_input or {}).get(item.key, current) for item in PAGES[step_id]}
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(self._page_schema(step_id), suggested),
            description_placeholders=placeholders,
            errors=errors,
        )

    async def async_step_general(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Person, notifications and dashboard."""
        if user_input is not None:
            return self.async_create_entry(data=self._page_options("general", user_input))
        return self._show_page("general", user_input)

    async def async_step_worktime(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Daily target, breaks, working days and absences."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._page_errors("worktime", user_input)
            if not errors:
                return self.async_create_entry(data=self._page_options("worktime", user_input))
        return self._show_page(
            "worktime",
            user_input,
            placeholders=_worktime_placeholders(self._current),
            errors=errors,
        )

    async def async_step_detection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Laptop, office zone and business trip."""
        if user_input is not None:
            return self.async_create_entry(data=self._page_options("detection", user_input))
        live = "–"
        if (entity_id := self._current.get(CONF_LAPTOP_ENTITY)) and (
            state := self.hass.states.get(entity_id)
        ):
            since = dt_util.as_local(state.last_changed).strftime("%d.%m. %H:%M")
            live = f"{entity_id}: „{state.state}“ seit {since}"
        return self._show_page("detection", user_input, placeholders={"live": live})

    async def async_step_car_tax(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Company car; optionally continue with the tax parameters of a year."""
        if user_input is not None:
            options = self._page_options("car_tax", user_input)
            if year := (user_input.get("tax") or {}).get(CONF_TAX_YEAR):
                self._pending = options
                self._tax_year = int(year)
                return await self.async_step_tax_year()
            return self.async_create_entry(data=options)
        return self._show_page("car_tax", user_input)

    async def async_step_actions(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Actions per location."""
        if user_input is not None:
            return self.async_create_entry(data=self._page_options("actions", user_input))
        return self._show_page("actions", user_input)

    async def async_step_tax_year(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Tax parameters of the selected year."""
        year = self._tax_year or dt_util.now().year
        base = self._pending if self._pending is not None else self._current
        if user_input is not None:
            return self.async_create_entry(data=apply_tax_year(base, year, user_input))
        return self.async_show_form(
            step_id="tax_year",
            data_schema=self.add_suggested_values_to_schema(
                tax_year_schema(), tax_year_values(base, year)
            ),
            description_placeholders={"year": str(year)},
        )
