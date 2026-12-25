"""WebSocket commands for the Lovelace cards of the integration.

The cards never contain entity ids. They refer to entities by the key of the
integration (``work_today``, ``tax_current.office_days`` ...) and resolve it at
runtime through the unique id in the entity registry. Renamed entity ids,
other names, areas or languages therefore keep working.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN, Location
from .coordinator import ArbeitszeitConfigEntry, ArbeitszeitCoordinator
from .entity import DEVICE_TAX_CURRENT, DEVICE_TAX_PREVIOUS
from .excel_import import (
    SKIP,
    ExcelImportError,
    Request,
    async_apply,
    async_open_upload,
    async_undo,
    get_upload,
    history,
    preview,
)
from .ledger import Span, target_for_day
from .logic.timesheet import Role
from .logic.travel import local_dates
from .models import BreakEntry, TripEntry

WS_ENTITIES = f"{DOMAIN}/entities"
WS_SUBSCRIBE_ENTITIES = f"{DOMAIN}/subscribe_entities"
WS_DAY = f"{DOMAIN}/day"
WS_IMPORT_OPEN = f"{DOMAIN}/import_open"
WS_IMPORT_PREVIEW = f"{DOMAIN}/import_preview"
WS_IMPORT_APPLY = f"{DOMAIN}/import_apply"
WS_IMPORT_UNDO = f"{DOMAIN}/import_undo"
WS_IMPORT_LIST = f"{DOMAIN}/import_list"

_TAX_DEVICES = (DEVICE_TAX_CURRENT, DEVICE_TAX_PREVIOUS)


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the WebSocket commands."""
    websocket_api.async_register_command(hass, ws_entities)
    websocket_api.async_register_command(hass, ws_subscribe_entities)
    for command in (
        ws_day,
        ws_import_open,
        ws_import_preview,
        ws_import_apply,
        ws_import_undo,
        ws_import_list,
    ):
        websocket_api.async_register_command(hass, command)


def _entry(hass: HomeAssistant) -> ArbeitszeitConfigEntry | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0] if entries else None


def key_for_unique_id(entry_id: str, unique_id: str) -> str | None:
    """Key of the integration for a unique id (``tax_current.office_days``)."""
    prefix = f"{entry_id}_"
    if not unique_id.startswith(prefix):
        return None
    rest = unique_id[len(prefix) :]
    for device in _TAX_DEVICES:
        if rest.startswith(f"{device}_"):
            return f"{device}.{rest[len(device) + 1 :]}"
    return rest


@callback
def async_entity_map(hass: HomeAssistant) -> dict[str, str | None]:
    """Key → current entity id; ``None`` for disabled entities."""
    entry = _entry(hass)
    if entry is None:
        return {}
    registry = er.async_get(hass)
    result: dict[str, str | None] = {}
    for reg in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg.platform != DOMAIN or not reg.unique_id:
            continue
        key = key_for_unique_id(entry.entry_id, reg.unique_id)
        if key is not None:
            result[key] = None if reg.disabled_by else reg.entity_id
    return dict(sorted(result.items()))


def _payload(hass: HomeAssistant) -> dict[str, Any]:
    entry = _entry(hass)
    return {
        "entry_id": entry.entry_id if entry else None,
        "language": hass.config.language,
        "entities": async_entity_map(hass),
    }


@websocket_api.websocket_command({vol.Required("type"): WS_ENTITIES})
@callback
def ws_entities(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the current key → entity id mapping."""
    connection.send_result(msg["id"], _payload(hass))


@websocket_api.websocket_command({vol.Required("type"): WS_SUBSCRIBE_ENTITIES})
@callback
def ws_subscribe_entities(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the mapping now and again whenever it changes."""
    last = _payload(hass)

    @callback
    def _changed(_event: Event | None = None) -> None:
        nonlocal last
        current = _payload(hass)
        if current != last:
            last = current
            connection.send_message(websocket_api.event_message(msg["id"], current))

    connection.subscriptions[msg["id"]] = hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED, _changed
    )
    connection.send_result(msg["id"])
    connection.send_message(websocket_api.event_message(msg["id"], last))


def _iso(value: datetime | None) -> str | None:
    return dt_util.as_local(value).isoformat() if value else None


def _span(span: Span, sources: dict[str, Any]) -> dict[str, Any]:
    entry = sources.get(span.session_id)
    return {
        "id": span.session_id,
        "start": _iso(span.start),
        "end": None if span.is_open else _iso(span.end),
        "location": span.location.value,
        "open": span.is_open,
        "source": entry.source.value if entry else None,
        "note": getattr(entry, "note", None),
    }


def _break(entry: BreakEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "start": _iso(entry.start),
        "end": _iso(entry.end),
        "minutes": entry.minutes,
        "source": entry.source.value,
        "note": entry.note,
    }


def _trip(coordinator: ArbeitszeitCoordinator, trip_id: str | None) -> dict[str, Any] | None:
    """The business trip touching a day, with its evaluation per calendar day."""
    if trip_id is None:
        return None
    current = coordinator.open_trip
    if current is not None and current.id == trip_id:
        places, streets = coordinator.open_trip_places(current)
        days = local_dates(current.start, max(current.start, dt_util.now()), coordinator.tz)
        return {
            "id": current.id,
            "open": True,
            "start": _iso(current.start),
            "end": None,
            "source": current.source.value,
            "days": [
                {"date": key, "place": places.get(key), "street": streets.get(key)}
                for key in (d.isoformat() for d in days)
            ],
        }
    trip = coordinator.ledger.get(trip_id)
    if not isinstance(trip, TripEntry):
        return None
    result = coordinator.trip_result(trip)
    places, streets = trip.places or {}, trip.streets or {}
    return {
        "id": trip.id,
        "open": False,
        "start": _iso(trip.start),
        "end": _iso(trip.end),
        "source": trip.source.value,
        "note": trip.note,
        "overnight": trip.overnight,  # None: automatic
        "multi_day": result.overnight,
        "meals": trip.meals,  # None: automatic
        "reimbursed": trip.reimbursed,  # None: from the options
        "unlimited": trip.unlimited,  # exempt from the three-month limit
        "days": [
            {
                "date": d.day.isoformat(),
                "kind": d.kind.value,
                "allowance": float(d.allowance),
                "meals": d.meals,
                "cut": float(d.cut),
                "net": float(d.net),
                "reimbursed": float(d.reimbursed),
                "deductible": float(d.deductible),
                "place": places.get(d.day.isoformat()),
                "street": streets.get(d.day.isoformat()),
                "expired": d.expired,  # three months at the place are over
            }
            for d in result.days
        ],
        "allowance": float(result.allowance),
        "cut": float(result.cut),
        "net": float(result.net),
        "reimbursed_total": float(result.reimbursed),
        "deductible": float(result.deductible),
    }


@websocket_api.websocket_command({vol.Required("type"): WS_DAY, vol.Optional("datum"): cv.date})
@callback
def ws_day(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Sessions, breaks and sums of one day (for the correction card)."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "The integration is not loaded.")
        return
    coordinator = entry.runtime_data
    day: date = msg.get("datum") or coordinator.today()
    now = dt_util.now()
    settings = coordinator.settings.day_settings
    open_session = coordinator.open_session
    ledger = coordinator.ledger
    summary = ledger.summarize(day, settings, open_session, now)
    sources = {s.id: s for s in ledger.sessions(day)}
    if open_session is not None:
        sources[open_session.id] = open_session
    status = coordinator.workday.status(day)
    work = summary.work
    connection.send_result(
        msg["id"],
        {
            "date": day.isoformat(),
            "today": day == coordinator.today(),
            "day_type": summary.day_type.value,
            "manual_day_type": summary.manual_day_type.value if summary.manual_day_type else None,
            "holiday": summary.holiday,
            "company_car_used": summary.company_car_used,
            "scheduled_workday": status.scheduled,
            "target_minutes": target_for_day(
                summary.day_type, status.scheduled, settings.target_minutes
            ),
            "net_minutes": work.net_minutes,
            "gross_minutes": work.gross_minutes,
            "break_minutes": work.total_break_minutes,
            "deduction_minutes": work.deduction_minutes,
            "sessions": [_span(s, sources) for s in summary.sessions],
            "breaks": [_break(b) for b in sorted(ledger.breaks(day), key=_break_sort)],
            "open_session": {
                "id": open_session.id,
                "start": _iso(open_session.start),
                "location": open_session.location.value,
            }
            if open_session
            else None,
            "trip": _trip(coordinator, summary.trip_id),
            "places": coordinator.known_places(),
        },
    )


def _break_sort(entry: BreakEntry) -> tuple[int, str]:
    return (0, entry.start.isoformat()) if entry.start else (1, entry.created.isoformat())


# ---------------------------------------------------------------------------
# Excel import
# ---------------------------------------------------------------------------
_REQUEST_SCHEMA = {
    vol.Optional("sheet"): cv.positive_int,
    vol.Optional("header_row"): cv.positive_int,  # 0: the table has no header
    vol.Optional("columns"): {
        vol.Coerce(int): vol.Any(None, vol.All(str, vol.Coerce(Role))),
    },
    vol.Optional("locations"): {str: vol.Any(None, vol.In([SKIP, *(x.value for x in Location)]))},
}


def _request(msg: dict[str, Any]) -> Request:
    return Request(
        sheet=msg.get("sheet"),
        header_row=msg.get("header_row"),
        columns=msg.get("columns"),
        locations=msg.get("locations") or {},
    )


def _coordinator(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> ArbeitszeitCoordinator | None:
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "The integration is not loaded.")
        return None
    return entry.runtime_data


def _import_error(
    connection: websocket_api.ActiveConnection, msg: dict[str, Any], err: ExcelImportError
) -> None:
    connection.send_error(msg["id"], err.code, f"Excel import: {err.code}")


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_IMPORT_OPEN,
        vol.Required("file_id"): str,
        vol.Required("name"): vol.All(str, vol.Length(max=255)),
    }
)
@websocket_api.async_response
async def ws_import_open(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read an uploaded Excel file and return the preview."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    try:
        upload = await async_open_upload(hass, msg["file_id"], msg["name"])
        result = preview(coordinator, upload, Request())
    except ExcelImportError as err:
        _import_error(connection, msg, err)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {vol.Required("type"): WS_IMPORT_PREVIEW, vol.Required("upload_id"): str, **_REQUEST_SCHEMA}
)
@callback
def ws_import_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Preview with changed assignments."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    try:
        result = preview(coordinator, get_upload(hass, msg["upload_id"]), _request(msg))
    except ExcelImportError as err:
        _import_error(connection, msg, err)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_IMPORT_APPLY,
        vol.Required("upload_id"): str,
        **_REQUEST_SCHEMA,
        vol.Optional("replace", default=list): [cv.date],
    }
)
@websocket_api.async_response
async def ws_import_apply(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Write the previewed times; conflicts only for the days in ``replace``."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    try:
        upload = get_upload(hass, msg["upload_id"])
        result = await async_apply(coordinator, upload, _request(msg), set(msg["replace"]))
    except ExcelImportError as err:
        _import_error(connection, msg, err)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {vol.Required("type"): WS_IMPORT_UNDO, vol.Required("import_id"): str}
)
@websocket_api.async_response
async def ws_import_undo(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Take back a whole import."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    try:
        result = await async_undo(coordinator, msg["import_id"])
    except ExcelImportError as err:
        _import_error(connection, msg, err)
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): WS_IMPORT_LIST})
@callback
def ws_import_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Earlier imports, newest first."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"imports": history(coordinator)})
