"""Services (fallback for shortcuts, dashboard and automations)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date, datetime, time
import re
from typing import Any

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .assistant import ANSWERS
from .companion import ScriptsError, async_create_scripts, build_scripts, status_info
from .const import DOMAIN, DayType, Location, Source
from .coordinator import UNCHANGED, ArbeitszeitCoordinator
from .csv_import import async_import
from .dashboard import (
    DASHBOARD_URL_PATH,
    async_create_dashboard,
    build_dashboard_config,
    dashboard_exists,
)
from .export import async_export
from .logic.time_input import parse_time_input
from .models import OpenTrip, TripEntry

SERVICE_START = "start"
SERVICE_STOP = "stop"
SERVICE_SET_DAY_TYPE = "set_tagestyp"
SERVICE_CORRECT_SESSION = "correct_session"
SERVICE_ADD_BREAK = "add_pause"
SERVICE_RESPOND = "respond_suggestion"
SERVICE_EXPORT = "export"
SERVICE_IMPORT = "import_csv"
SERVICE_CREATE_DASHBOARD = "create_dashboard"
SERVICE_STATUS = "status"
SERVICE_CREATE_SCRIPTS = "create_scripts"
SERVICE_CORRECT_TRIP = "correct_trip"

ATTR_LOCATION = "ort"
ATTR_TIME = "zeitpunkt"
ATTR_DATE = "datum"
ATTR_TYPE = "typ"
ATTR_COMPANY_CAR = "dienstwagen_genutzt"
ATTR_START = "start"
ATTR_END = "ende"
ATTR_REASON = "begruendung"
ATTR_SESSION_ID = "sitzung_id"
ATTR_BREAK_ID = "pause_id"
ATTR_DELETE = "loeschen"
ATTR_DURATION = "dauer"
ATTR_SUGGESTION_ID = "vorschlag_id"
ATTR_ANSWER = "antwort"
ATTR_INPUT = "eingabe"
ATTR_FROM = "von"
ATTR_TO = "bis"
ATTR_FILE = "datei"
ATTR_URL_PATH = "url_path"
ATTR_TITLE = "titel"
ATTR_CONFIG_ONLY = "nur_konfiguration"
ATTR_FEEDBACK = "rueckmeldung"
ATTR_NOTIFY = "benachrichtigen"
ATTR_TRIP_ID = "reise_id"
ATTR_DEPARTURE = "abfahrt"
ATTR_RETURN = "rueckkehr"
ATTR_OVERNIGHT = "uebernachtung"
ATTR_MEALS = "mahlzeiten"
ATTR_REIMBURSED = "erstattet"
ATTR_PLACES = "orte"
ATTR_UNLIMITED = "ohne_dreimonatsfrist"
ATTR_NOTE = "notiz"

DAY_TYPE_AUTO = "automatisch"
DAY_TYPE_AUTO_ALIASES = {DAY_TYPE_AUTO, "automatic"}
CAR_YES = "ja"
CAR_NO = "nein"
CAR_AUTO = "automatisch"
AUTO_ALIASES = {"automatisch", "automatic", "auto"}

MAX_PLACE_LENGTH = 100
_DAY_ASSIGNMENT = re.compile(r"\d{4}-\d{2}-\d{2}\s*=")


def _local_datetime(value: Any) -> datetime:
    """A time (today) or a date and time; naive values are local time."""
    if isinstance(value, datetime):
        parsed: datetime | None = value
    else:
        text = str(value).strip()
        if (clock := parse_time_input(text)) is not None:
            return datetime.combine(
                dt_util.now().date(), clock, tzinfo=dt_util.get_default_time_zone()
            )
        parsed = dt_util.parse_datetime(text)
    if parsed is None:
        raise vol.Invalid("invalid time, use HH:MM or YYYY-MM-DD HH:MM")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    return parsed


def _time(value: Any) -> time:
    """Time of day; accepts the formats of the notification input too."""
    if isinstance(value, time):
        return value
    if (clock := parse_time_input(str(value))) is not None:
        return clock
    return cv.time(value)


def _meals(value: Any) -> dict[str, str] | None:
    """Provided meals per day: a mapping or "2026-12-16=f, 2026-12-17=fma".

    "automatisch" means the default (breakfast after a night), an empty
    value no meals at all.
    """
    if value is None:
        return {}
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in AUTO_ALIASES:
            return None
        pairs: dict[str, str] = {}
        for part in filter(None, (p.strip() for p in text.replace(";", ",").split(","))):
            key, sep, letters = part.replace(":", "=").partition("=")
            if not sep:
                raise vol.Invalid("invalid meals, use YYYY-MM-DD=fma")
            pairs[key.strip()] = letters.strip()
        value = pairs
    if not isinstance(value, dict):
        raise vol.Invalid("invalid meals, use YYYY-MM-DD=fma")
    result: dict[str, str] = {}
    for key, letters in value.items():
        try:
            day = key if isinstance(key, date) else date.fromisoformat(str(key).strip())
        except ValueError as err:
            raise vol.Invalid(f"invalid date {key!r}") from err
        text = str(letters or "").lower()
        if any(ch not in "fma ," for ch in text):
            raise vol.Invalid(f"invalid meals {letters!r}, use f, m, a")
        result[day.isoformat()] = text
    return result


def _places(value: Any) -> dict[str, str] | str | None:
    """Places per day: a mapping, "2026-12-15=Hamburg, 2026-12-16=Bremen" or one for all days.

    Days that are not named stay as they are; an empty value removes the places.
    """
    if value is None or isinstance(value, str):
        text = (value or "").strip()
        if not _DAY_ASSIGNMENT.match(text):
            return _place(text) or None
        parts = re.split(r"[,;]\s*(?=\d{4}-\d{2}-\d{2}\s*=)", text)
        value = {day.strip(): place for day, _, place in (p.partition("=") for p in parts)}
    if not isinstance(value, dict):
        raise vol.Invalid("invalid places, use YYYY-MM-DD=Hamburg")
    result: dict[str, str] = {}
    for key, place in value.items():
        try:
            day = key if isinstance(key, date) else date.fromisoformat(str(key).strip())
        except ValueError as err:
            raise vol.Invalid(f"invalid date {key!r}") from err
        result[day.isoformat()] = _place(place)
    return result


def _place(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_PLACE_LENGTH:
        raise vol.Invalid(f"place too long (at most {MAX_PLACE_LENGTH} characters)")
    return text


def _yes_no(value: Any) -> bool:
    """Boolean that also accepts the German "ja"/"nein"."""
    if isinstance(value, str) and value.strip().lower() in (CAR_YES, CAR_NO):
        return value.strip().lower() == CAR_YES
    return cv.boolean(value)


def _auto_or(validator: Callable[[Any], Any]) -> Callable[[Any], Any]:
    def _validate(value: Any) -> Any:
        if isinstance(value, str) and value.strip().lower() in AUTO_ALIASES:
            return None
        return validator(value)

    return _validate


LOCATIONS = [loc.value for loc in Location]

START_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_LOCATION): vol.In(LOCATIONS),
        vol.Optional(ATTR_TIME): _local_datetime,
        vol.Optional(ATTR_FEEDBACK, default=False): cv.boolean,
    }
)
STOP_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_TIME): _local_datetime,
        vol.Optional(ATTR_FEEDBACK, default=False): cv.boolean,
    }
)
SET_DAY_TYPE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DATE): cv.date,
        vol.Optional(ATTR_TYPE): vol.In([*DAY_TYPE_AUTO_ALIASES, *(dt.value for dt in DayType)]),
        vol.Optional(ATTR_COMPANY_CAR): vol.In([CAR_YES, CAR_NO, CAR_AUTO]),
        vol.Optional(ATTR_REASON): cv.string,
    }
)
CORRECT_SESSION_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DATE): cv.date,
        vol.Optional(ATTR_START): _time,
        vol.Optional(ATTR_END): _time,
        vol.Optional(ATTR_LOCATION): vol.In(LOCATIONS),
        vol.Optional(ATTR_REASON): cv.string,
        vol.Optional(ATTR_SESSION_ID): cv.string,
        vol.Optional(ATTR_DELETE, default=False): cv.boolean,
    }
)
ADD_BREAK_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DATE): cv.date,
        vol.Optional(ATTR_START): _time,
        vol.Optional(ATTR_END): _time,
        vol.Optional(ATTR_DURATION): vol.All(vol.Coerce(int), vol.Range(min=1, max=600)),
        vol.Optional(ATTR_REASON): cv.string,
        vol.Optional(ATTR_BREAK_ID): cv.string,
        vol.Optional(ATTR_DELETE, default=False): cv.boolean,
    }
)


CORRECT_TRIP_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_TRIP_ID): cv.string,
        vol.Optional(ATTR_DEPARTURE): _local_datetime,
        vol.Optional(ATTR_RETURN): _local_datetime,
        vol.Optional(ATTR_OVERNIGHT): _auto_or(_yes_no),
        vol.Optional(ATTR_MEALS): _meals,
        vol.Optional(ATTR_REIMBURSED): _auto_or(
            vol.All(vol.Coerce(float), vol.Range(min=0, max=100000))
        ),
        vol.Optional(ATTR_PLACES): _places,
        vol.Optional(ATTR_UNLIMITED): _yes_no,
        vol.Optional(ATTR_NOTE): vol.Any(None, cv.string),
        vol.Optional(ATTR_DELETE, default=False): cv.boolean,
    }
)


def get_coordinator(hass: HomeAssistant) -> ArbeitszeitCoordinator:
    """The coordinator of the (single) loaded config entry."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return entries[0].runtime_data


def _today(call: ServiceCall) -> date:
    return call.data.get(ATTR_DATE) or dt_util.now().date()


async def _start(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    location = Location(call.data[ATTR_LOCATION])
    session = await coordinator.async_start(location, call.data.get(ATTR_TIME), Source.SERVICE)
    if call.data[ATTR_FEEDBACK] and coordinator.assistant is not None:
        await coordinator.assistant.async_stamp_feedback("start", location, Source.SERVICE)
    return {ATTR_SESSION_ID: session.id, ATTR_START: session.start.isoformat()}


async def _stop(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    feedback = call.data[ATTR_FEEDBACK] and coordinator.assistant is not None
    current = coordinator.open_session
    if current is None and feedback:
        # A tap on the watch should answer, not fail
        await coordinator.assistant.async_not_running_feedback()
        return {"sitzungen": []}
    entries = await coordinator.async_stop(call.data.get(ATTR_TIME), Source.SERVICE)
    if feedback and current is not None:
        end = entries[-1].end if entries else None
        await coordinator.assistant.async_stamp_feedback(
            "stop", current.location, Source.SERVICE, end
        )
    return {"sitzungen": [e.id for e in entries]}


async def _set_day_type(call: ServiceCall) -> None:
    coordinator = get_coordinator(call.hass)
    day_type: Any = UNCHANGED
    if (raw := call.data.get(ATTR_TYPE)) is not None:
        day_type = None if raw in DAY_TYPE_AUTO_ALIASES else DayType(raw)
    car: Any = UNCHANGED
    if (raw := call.data.get(ATTR_COMPANY_CAR)) is not None:
        car = {CAR_YES: True, CAR_NO: False, CAR_AUTO: None}[raw]
    await coordinator.async_set_day_type(
        _today(call), day_type, car, Source.SERVICE, call.data.get(ATTR_REASON)
    )


async def _correct_session(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    location = call.data.get(ATTR_LOCATION)
    entries = await coordinator.async_correct_session(
        call.data.get(ATTR_DATE),
        call.data.get(ATTR_START),
        call.data.get(ATTR_END),
        Location(location) if location else None,
        call.data.get(ATTR_REASON),
        call.data.get(ATTR_SESSION_ID),
        call.data[ATTR_DELETE],
    )
    return {"eintraege": [e.id for e in entries]}


async def _correct_trip(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    data = call.data
    kwargs: dict[str, Any] = {}
    for attr, key in (
        (ATTR_OVERNIGHT, "overnight"),
        (ATTR_MEALS, "meals"),
        (ATTR_REIMBURSED, "reimbursed"),
        (ATTR_PLACES, "places"),
        (ATTR_UNLIMITED, "unlimited"),
        (ATTR_NOTE, "note"),
    ):
        if attr in data:
            kwargs[key] = data[attr]
    if "note" in kwargs and not kwargs["note"]:
        kwargs["note"] = None
    result = await coordinator.async_correct_trip(
        data.get(ATTR_TRIP_ID),
        data.get(ATTR_DEPARTURE),
        data.get(ATTR_RETURN),
        delete=data[ATTR_DELETE],
        **kwargs,
    )
    if isinstance(result, TripEntry):
        return {ATTR_TRIP_ID: result.id, "eintrag": result.id}
    if isinstance(result, OpenTrip):
        return {ATTR_TRIP_ID: result.id, ATTR_DEPARTURE: result.start.isoformat()}
    return {"eintrag": result.id if result is not None else None}


async def _add_break(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    if call.data[ATTR_DELETE]:
        if not (break_id := call.data.get(ATTR_BREAK_ID)):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="break_id_required"
            )
        await coordinator.async_delete_break(break_id, Source.SERVICE, call.data.get(ATTR_REASON))
        return {ATTR_BREAK_ID: break_id}
    entry = await coordinator.async_add_break(
        _today(call),
        call.data.get(ATTR_START),
        call.data.get(ATTR_END),
        call.data.get(ATTR_DURATION),
        Source.SERVICE,
        call.data.get(ATTR_REASON),
    )
    return {ATTR_BREAK_ID: entry.id}


RESPOND_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_SUGGESTION_ID): cv.string,
        vol.Required(ATTR_ANSWER): vol.In(ANSWERS),
        vol.Optional(ATTR_TIME): _local_datetime,
        vol.Optional(ATTR_INPUT): cv.string,
    }
)


async def _respond(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    suggestion = await coordinator.assistant.async_respond(
        call.data.get(ATTR_SUGGESTION_ID),
        call.data[ATTR_ANSWER],
        call.data.get(ATTR_TIME),
        call.data.get(ATTR_INPUT),
    )
    current = coordinator.assistant.get(suggestion.id) or suggestion
    return {ATTR_SUGGESTION_ID: current.id, "status": current.status.value}


EXPORT_SCHEMA = vol.Schema({vol.Required(ATTR_FROM): cv.date, vol.Required(ATTR_TO): cv.date})
IMPORT_SCHEMA = vol.Schema({vol.Required(ATTR_FILE): cv.string})


async def _export(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    first, last = call.data[ATTR_FROM], call.data[ATTR_TO]
    if last < first:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="range_invalid")
    return await async_export(coordinator, first, last)


async def _import(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    return await async_import(coordinator, call.data[ATTR_FILE].strip())


CREATE_DASHBOARD_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_URL_PATH, default=DASHBOARD_URL_PATH): vol.All(
            cv.string, vol.Match(r"^[a-z0-9]+(-[a-z0-9]+)+$")
        ),
        vol.Optional(ATTR_TITLE): cv.string,
        vol.Optional(ATTR_CONFIG_ONLY, default=False): cv.boolean,
    }
)


async def _create_dashboard(call: ServiceCall) -> ServiceResponse:
    hass = call.hass
    get_coordinator(hass)
    url_path = call.data[ATTR_URL_PATH]
    if call.data[ATTR_CONFIG_ONLY]:
        return {"konfiguration": build_dashboard_config(hass.config.language)}
    if dashboard_exists(hass, url_path):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="dashboard_exists",
            translation_placeholders={"url_path": url_path},
        )
    try:
        config = await async_create_dashboard(hass, url_path, call.data.get(ATTR_TITLE))
    except HomeAssistantError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="dashboard_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    return {ATTR_URL_PATH: url_path, "link": f"/{url_path}/0", "konfiguration": config}


STATUS_SCHEMA = vol.Schema({vol.Optional(ATTR_NOTIFY, default=True): cv.boolean})


async def _status(call: ServiceCall) -> ServiceResponse:
    coordinator = get_coordinator(call.hass)
    coordinator.publish()  # fresh to the minute
    info = status_info(coordinator.data, call.hass.config.language)
    notified = False
    if call.data[ATTR_NOTIFY] and coordinator.assistant is not None:
        notified = await coordinator.assistant.async_status_notification(info)
    return {**info, "benachrichtigt": notified}


CREATE_SCRIPTS_SCHEMA = vol.Schema({vol.Optional(ATTR_CONFIG_ONLY, default=False): cv.boolean})


async def _create_scripts(call: ServiceCall) -> ServiceResponse:
    hass = call.hass
    get_coordinator(hass)
    if call.data[ATTR_CONFIG_ONLY]:
        return {"konfiguration": build_scripts(hass.config.language)}
    try:
        return await async_create_scripts(hass, hass.config.language)
    except ScriptsError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=err.key,
            translation_placeholders={"error": err.error} if err.error else None,
        ) from err


_SERVICES: dict[
    str, tuple[Callable[[ServiceCall], Awaitable[Any]], vol.Schema, SupportsResponse]
] = {
    SERVICE_START: (_start, START_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_STOP: (_stop, STOP_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_SET_DAY_TYPE: (_set_day_type, SET_DAY_TYPE_SCHEMA, SupportsResponse.NONE),
    SERVICE_CORRECT_SESSION: (
        _correct_session,
        CORRECT_SESSION_SCHEMA,
        SupportsResponse.OPTIONAL,
    ),
    SERVICE_ADD_BREAK: (_add_break, ADD_BREAK_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_RESPOND: (_respond, RESPOND_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_EXPORT: (_export, EXPORT_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_IMPORT: (_import, IMPORT_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_CREATE_DASHBOARD: (
        _create_dashboard,
        CREATE_DASHBOARD_SCHEMA,
        SupportsResponse.OPTIONAL,
    ),
    SERVICE_STATUS: (_status, STATUS_SCHEMA, SupportsResponse.OPTIONAL),
    SERVICE_CREATE_SCRIPTS: (
        _create_scripts,
        CREATE_SCRIPTS_SCHEMA,
        SupportsResponse.OPTIONAL,
    ),
    SERVICE_CORRECT_TRIP: (_correct_trip, CORRECT_TRIP_SCHEMA, SupportsResponse.OPTIONAL),
}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the services."""
    for name, (handler, schema, supports_response) in _SERVICES.items():
        hass.services.async_register(
            DOMAIN, name, handler, schema=schema, supports_response=supports_response
        )
