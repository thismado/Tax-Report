"""WebSocket commands of the settings card ("Einstellungen" view of the dashboard).

The sections come from the same schemas as the options dialog (``PAGES`` in
``config_flow.py``): fields with their selectors, translated labels and the
current values. Saving uses the same validation as the dialog, so both stay
in step. Only administrators can change settings.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
import probatio
import voluptuous as vol

from .config_flow import (
    PAGES,
    find_section,
    notify_services,
    tax_year_schema,
    tax_year_values,
    validate_section,
    validate_tax_year,
    worktime_schema,
)
from .const import (
    CONF_BREAK_AUTO,
    CONF_DAILY_TARGET_HOURS,
    CONF_DASHBOARD_PATH,
    CONF_EVENING_ENABLED,
    CONF_EVENING_TIME,
    CONF_LAPTOP_ENTITY,
    CONF_NOTIFY_SERVICE,
    CONF_OFFICE_ZONE,
    CONF_PERSON,
    CONF_REMINDER_TIME,
    CONF_TAX_OVERRIDES,
    CONF_TRIP_CALENDAR,
    CONF_WORKDAYS,
    DOMAIN,
    SIGNAL_SETTINGS,
)
from .coordinator import ArbeitszeitConfigEntry
from .detectors import in_zone
from .settings import merged_options
from .tax_params import OVERRIDABLE_FIELDS, default_parameters
from .workday import has_holiday_source

WS_SETTINGS = f"{DOMAIN}/settings"
WS_SUBSCRIBE_SETTINGS = f"{DOMAIN}/subscribe_settings"
WS_SETTINGS_UPDATE = f"{DOMAIN}/settings/update"
WS_SETTINGS_TEST = f"{DOMAIN}/settings/test_notification"
WS_SETTINGS_PREVIEW = f"{DOMAIN}/settings/preview"

TAX_YEAR_PREFIX = "tax_year:"
# The most used settings (they also exist as entities), shown first
QUICK_FIELDS: tuple[tuple[str, str], ...] = (
    ("worktime.target", CONF_DAILY_TARGET_HOURS),
    ("worktime.workdays", CONF_WORKDAYS),
    ("worktime.target", CONF_BREAK_AUTO),
    ("general.notifications", CONF_REMINDER_TIME),
    ("general.notifications", CONF_EVENING_ENABLED),
    ("general.notifications", CONF_EVENING_TIME),
)
_FIRST_YEAR, _LAST_YEAR = 2020, 2100

_TEST_TEXTS = {
    "de": (
        "Test von Arbeitszeit & Steuer",
        "So sehen die Benachrichtigungen aus. Tippen öffnet das Dashboard.",
    ),
    "en": (
        "Test from Arbeitszeit & Steuer",
        "This is how the notifications look. Tap to open the dashboard.",
    ),
}


@callback
def async_setup_settings_websocket(hass: HomeAssistant) -> None:
    """Register the WebSocket commands of the settings card."""
    websocket_api.async_register_command(hass, ws_settings)
    websocket_api.async_register_command(hass, ws_subscribe_settings)
    websocket_api.async_register_command(hass, ws_settings_update)
    websocket_api.async_register_command(hass, ws_settings_test)
    websocket_api.async_register_command(hass, ws_settings_preview)


def _entry(hass: HomeAssistant) -> ArbeitszeitConfigEntry | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0] if entries else None


# ---------------------------------------------------------------------------
# Payload
# ---------------------------------------------------------------------------
class _Texts:
    """Translated texts of the options dialog and the selectors."""

    def __init__(self, options: dict[str, str], selectors: dict[str, str]) -> None:
        self._options = options
        self._selectors = selectors

    def option(self, key: str) -> str | None:
        return self._options.get(f"component.{DOMAIN}.options.{key}")

    def select_option(self, translation_key: str | None, value: str) -> str:
        if not translation_key:
            return value
        key = f"component.{DOMAIN}.selector.{translation_key}.options.{value}"
        return self._selectors.get(key, value)


async def _async_texts(hass: HomeAssistant, language: str) -> _Texts:
    options = await async_get_translations(hass, language, "options", [DOMAIN])
    selectors = await async_get_translations(hass, language, "selector", [DOMAIN])
    return _Texts(options, selectors)


def _fields(schema: vol.Schema, texts: _Texts, base: str) -> list[dict[str, Any]]:
    """Serialized fields with selector, label, help text and select options."""
    fields: list[dict[str, Any]] = probatio.to_field_list(
        schema, custom_serializer=cv.custom_serializer
    )
    for field in fields:
        name = field["name"]
        field["label"] = texts.option(f"{base}.data.{name}") or name
        if description := texts.option(f"{base}.data_description.{name}"):
            field["description"] = description
        if (config := field.get("selector", {}).get("select")) is not None:
            values = [o["value"] if isinstance(o, dict) else o for o in config["options"]]
            field["options"] = [
                {"value": v, "label": texts.select_option(config.get("translation_key"), v)}
                for v in values
            ]
    return fields


def _values(schema: vol.Schema, options: Mapping[str, Any]) -> dict[str, Any]:
    return {str(k): options[str(k)] for k in schema.schema if str(k) in options}


def _sections(
    hass: HomeAssistant, options: Mapping[str, Any], texts: _Texts
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for page, items in PAGES.items():
        for item in items:
            if not item.store:
                continue
            base = f"step.{page}.sections.{item.key}"
            schema = item.schema(hass)
            section: dict[str, Any] = {
                "id": f"{page}.{item.key}",
                "page": page,
                "page_title": texts.option(f"step.{page}.title") or page,
                "title": texts.option(f"{base}.name") or item.key,
                "fields": _fields(schema, texts, base),
                "values": _values(schema, options),
            }
            if description := texts.option(f"{base}.description"):
                section["description"] = description
            sections.append(section)
    return sections


def _tax_years(
    options: Mapping[str, Any], texts: _Texts, extra_years: list[int]
) -> list[dict[str, Any]]:
    this_year = dt_util.now().year
    overrides = options.get(CONF_TAX_OVERRIDES) or {}
    years = sorted(
        {this_year - 1, this_year, *(int(y) for y in overrides if y.isdigit()), *extra_years}
    )
    title = texts.option("step.tax_year.title") or "{year}"
    description = texts.option("step.tax_year.description") or ""
    fields = _fields(tax_year_schema(), texts, "step.tax_year")
    result = []
    for year in years:
        defaults = default_parameters(year)
        result.append(
            {
                "id": f"{TAX_YEAR_PREFIX}{year}",
                "year": year,
                "title": title.replace("{year}", str(year)),
                "description": description.replace("{year}", str(year)),
                "fields": fields,
                "values": tax_year_values(options, year),
                "defaults": {key: getattr(defaults, key) for key in OVERRIDABLE_FIELDS},
                "custom": str(year) in overrides,
            }
        )
    return result


def _live(
    hass: HomeAssistant, entry: ArbeitszeitConfigEntry, settings: Mapping[str, Any]
) -> dict[str, Any]:
    """Current state of the entities configured in ``settings`` (merged options)."""
    live: dict[str, Any] = {"notify_services": notify_services(hass)}
    if laptop := settings.get(CONF_LAPTOP_ENTITY):
        state = hass.states.get(laptop)
        live["laptop"] = {
            "entity_id": laptop,
            "state": state.state if state else None,
            "since": state.last_changed.isoformat() if state else None,
        }
    if zone := settings.get(CONF_OFFICE_ZONE):
        person = settings.get(CONF_PERSON)
        person_state = hass.states.get(person) if person else None
        zone_state = hass.states.get(zone)
        live["office_zone"] = {
            "entity_id": zone,
            "exists": zone_state is not None,
            "person_state": person_state.state if person_state else None,
            "inside": in_zone(hass, person_state, zone),
        }
    if calendar := settings.get(CONF_TRIP_CALENDAR):
        live["trip_calendar"] = {
            "entity_id": calendar,
            "exists": hass.states.get(calendar) is not None,
        }
    # public holidays cannot be recognized without one of these sources
    live["holiday_source"] = has_holiday_source(settings)
    data = entry.runtime_data.data
    live["target_reached"] = (
        data.target_reached_at.isoformat() if data and data.target_reached_at else None
    )
    return live


def _payload(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    texts: _Texts,
    language: str,
    can_edit: bool,
    extra_years: list[int] | None = None,
    options: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Everything the settings card shows.

    Synchronous on purpose: an awaited call in between could let a reload
    (after saved options) unload the entry while the payload is built.
    ``options`` are merged options (defaults included) to show instead of
    the saved ones.
    """
    if options is None:
        options = merged_options(entry.options)
    return {
        "entry_id": entry.entry_id,
        "can_edit": can_edit,
        "language": language,
        "sections": _sections(hass, options, texts),
        "quick": [{"section": section, "name": name} for section, name in QUICK_FIELDS],
        "tax_years": _tax_years(options, texts, extra_years or []),
        "live": _live(hass, entry, options),
        "dashboard_path": options.get(CONF_DASHBOARD_PATH),
    }


async def async_settings_payload(
    hass: HomeAssistant,
    language: str,
    can_edit: bool,
    extra_years: list[int] | None = None,
) -> dict[str, Any] | None:
    """The settings card payload, or ``None`` while the integration is not loaded."""
    texts = await _async_texts(hass, language)
    if (entry := _entry(hass)) is None:
        return None
    return _payload(hass, entry, texts, language, can_edit, extra_years)


def _error_messages(texts: _Texts, errors: Mapping[str, str]) -> dict[str, str]:
    return {field: texts.option(f"error.{key}") or key for field, key in errors.items()}


def _language(hass: HomeAssistant, msg: dict[str, Any]) -> str:
    return msg.get("language") or hass.config.language


_YEARS = vol.All(cv.ensure_list, [vol.All(vol.Coerce(int), vol.Range(_FIRST_YEAR, _LAST_YEAR))])


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SETTINGS,
        vol.Optional("language"): str,
        vol.Optional("extra_years"): _YEARS,
    }
)
@websocket_api.async_response
async def ws_settings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Sections, values and live state for the settings card."""
    payload = await async_settings_payload(
        hass, _language(hass, msg), connection.user.is_admin, msg.get("extra_years")
    )
    if payload is None:
        connection.send_error(msg["id"], "not_loaded", "The integration is not loaded")
        return
    connection.send_result(msg["id"], payload)


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SUBSCRIBE_SETTINGS,
        vol.Optional("language"): str,
        vol.Optional("extra_years"): _YEARS,
    }
)
@websocket_api.async_response
async def ws_subscribe_settings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Like ``settings``, sent again whenever the options change."""
    language = _language(hass, msg)
    extra_years = msg.get("extra_years")

    async def _async_send() -> None:
        payload = await async_settings_payload(
            hass, language, connection.user.is_admin, extra_years
        )
        # Not loaded (during a reload): the reloaded entry sends the signal again
        if payload is not None:
            connection.send_message(websocket_api.event_message(msg["id"], payload))

    @callback
    def _changed() -> None:
        hass.async_create_task(_async_send(), eager_start=True)

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_SETTINGS, _changed)
    connection.send_result(msg["id"])
    await _async_send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SETTINGS_UPDATE,
        vol.Required("section"): str,
        vol.Required("values"): dict,
        vol.Optional("language"): str,
        vol.Optional("extra_years"): _YEARS,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_settings_update(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save a section; missing values keep their current value, ``None`` clears."""
    language = _language(hass, msg)
    texts = await _async_texts(hass, language)
    # No await from here on: saving can start a reload that unloads the entry
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "The integration is not loaded")
        return
    section_id: str = msg["section"]
    current = merged_options(entry.options)
    if section_id.startswith(TAX_YEAR_PREFIX):
        try:
            year = _YEARS(section_id.removeprefix(TAX_YEAR_PREFIX))[0]
        except vol.Invalid:
            connection.send_error(msg["id"], "invalid_section", f"Unknown section {section_id}")
            return
        values = {**tax_year_values(current, year), **msg["values"]}
        options, errors = validate_tax_year(entry.options, year, values)
    else:
        page, _, key = section_id.partition(".")
        section = find_section(page, key)
        if section is None:
            connection.send_error(msg["id"], "invalid_section", f"Unknown section {section_id}")
            return
        values = {**_values(section.schema(hass), current), **msg["values"]}
        options, errors = validate_section(hass, page, key, values, entry.options)
    if errors:
        connection.send_result(
            msg["id"], {"saved": False, "errors": _error_messages(texts, errors)}
        )
        return
    changed = options != dict(entry.options)
    # Built before saving: HA starts the update listener eagerly, and its reload
    # can unload the entry before async_update_entry returns
    settings = _payload(
        hass, entry, texts, language, True, msg.get("extra_years"), merged_options(options)
    )
    # Answered first: the update listener may push newer settings to the card
    # before async_update_entry returns, and those must arrive last
    connection.send_result(msg["id"], {"saved": changed, "errors": {}, "settings": settings})
    if changed:
        hass.config_entries.async_update_entry(entry, options=options)


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SETTINGS_TEST,
        vol.Optional("service"): vol.Any(None, cv.string),
        vol.Optional("language"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_settings_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send a test notification (to the entered or the saved notify service)."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "The integration is not loaded")
        return
    settings = entry.runtime_data.settings
    service = msg.get("service") or settings.get(CONF_NOTIFY_SERVICE)
    if not service or "." not in service:
        connection.send_error(msg["id"], "no_notify_service", "No notify service is set")
        return
    language = _language(hass, msg)
    title, message = _TEST_TEXTS["de" if language.startswith("de") else "en"]
    data: dict[str, Any] = {"tag": "arbz_test", "group": "arbeitszeit"}
    if url := settings.get(CONF_DASHBOARD_PATH):
        data["url"] = url
    domain, name = service.split(".", 1)
    try:
        await hass.services.async_call(
            domain, name, {"title": title, "message": message, "data": data}, blocking=True
        )
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "send_failed", str(err))
        return
    connection.send_result(msg["id"], {"service": service})


_PREVIEW_KEYS = {str(k): v for k, v in worktime_schema().schema.items()}


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SETTINGS_PREVIEW,
        vol.Optional("values", default={}): {
            vol.Optional(key): vol.Any(None, value) for key, value in _PREVIEW_KEYS.items()
        },
    }
)
@callback
def ws_settings_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Today's target with changed daily target or break rules ("fertig um ...")."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "The integration is not loaded")
        return
    changes = {k: v for k, v in msg["values"].items() if v is not None}
    connection.send_result(msg["id"], entry.runtime_data.target_preview(changes))
