"""Short status for the Companion app: widgets, watch, Siri and notifications.

``status_info`` turns the snapshot into a few plain values and three short
lines. The sensor "Kurzstatus" shows them as attributes, the service
``status`` returns (and sends) them, and the scripts made by
``create_scripts`` use that service. Widgets can show the lines without any
template logic of their own.
"""

from __future__ import annotations

from datetime import datetime
import logging
import os
from typing import TYPE_CHECKING, Any, Final

from homeassistant.config import SCRIPT_CONFIG_PATH
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.file import write_utf8_file_atomic
from homeassistant.util.yaml import dump, load_yaml

from .const import DOMAIN, TODAY_OFF, DayType, Location
from .logic.time_input import format_hhmm

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitData

_LOGGER = logging.getLogger(__name__)

_TEXTS: Final = {
    "de": {
        "not_running": "Nicht eingestempelt",
        "since": "{location} seit {time}",
        "done": "Feierabend",
        "done_at": "Feierabend {time}",
        "today": "Heute {work} von {target} h",
        "today_no_target": "Heute {work} h",
        "reached_at": "Soll erreicht um {time}",
        "reached": "Soll erreicht ✓ {time}",
        "saldo_week": "Saldo Woche {saldo} h",
        "forgotten": "Ausstempeln vergessen?",
        Location.HOMEOFFICE: "Homeoffice",
        Location.OFFICE: "Büro",
        Location.BUSINESS_TRIP: "Dienstreise",
        DayType.VACATION: "Urlaub",
        DayType.SICK: "Krank",
        DayType.FREE: "Frei",
        DayType.HOLIDAY: "Feiertag",
    },
    "en": {
        "not_running": "Not clocked in",
        "since": "{location} since {time}",
        "done": "Done for today",
        "done_at": "Done at {time}",
        "today": "Today {work} of {target} h",
        "today_no_target": "Today {work} h",
        "reached_at": "Target reached at {time}",
        "reached": "Target reached ✓ {time}",
        "saldo_week": "Balance week {saldo} h",
        "forgotten": "Forgot to clock out?",
        Location.HOMEOFFICE: "Home office",
        Location.OFFICE: "Office",
        Location.BUSINESS_TRIP: "Business trip",
        DayType.VACATION: "Vacation",
        DayType.SICK: "Sick",
        DayType.FREE: "Free",
        DayType.HOLIDAY: "Holiday",
    },
}

# Attributes that change every minute or only repeat the others
UNRECORDED: Final = frozenset(
    {
        "heute",
        "heute_h",
        "soll_h",
        "fortschritt",
        "soll_erreicht_um",
        "soll_erreicht",
        "eingestempelt",
        "ort",
        "ort_text",
        "seit",
        "saldo_woche",
        "saldo_woche_h",
        "tagestyp",
        "ausstempeln_vergessen",
        "modus",
        "zeile_1",
        "zeile_2",
        "zeile_3",
        "text",
        "kurz",
    }
)


def texts_for(language: str | None) -> dict[Any, str]:
    """German for German, English for everything else."""
    return _TEXTS["de" if (language or "").lower().startswith("de") else "en"]


def _clock(value: datetime | None) -> str | None:
    return dt_util.as_local(value).strftime("%H:%M") if value else None


def _signed(minutes: int) -> str:
    return ("+" if minutes >= 0 else "") + format_hhmm(minutes)


def today_mode(data: ArbeitszeitData) -> str:
    """Option of the select "Heute" (``TODAY_MODES``).

    The running session's location, else an absence (vacation/sick/free, set
    or from a calendar), else ``free`` on holidays and days off, else
    ``off`` (not clocked in).
    """
    if (session := data.open_session) is not None:
        return session.location.value
    status = data.status
    if status.absence is not None:
        return status.absence.value
    if not status.scheduled:
        return DayType.FREE.value
    return TODAY_OFF


def status_info(data: ArbeitszeitData, language: str | None) -> dict[str, Any]:
    """Plain values and three short lines of today's status."""
    t = texts_for(language)
    summary = data.today
    net = summary.net_minutes
    target = data.target_minutes
    session = data.open_session
    reached_at = data.target_reached_at
    reached = bool(reached_at and reached_at <= data.now)
    work = format_hhmm(net)

    if session is not None:
        line_1 = t["since"].format(location=t[session.location], time=_clock(session.start))
        short = f"{t[session.location]} · {work}"
    elif summary.sessions:
        line_1 = t["done_at"].format(time=_clock(summary.sessions[-1].end))
        short = f"{t['done']} · {work}"
    elif (status := data.status).absence or not status.scheduled:
        # holiday, vacation/sick/free (set or from a calendar), weekend
        off = DayType.HOLIDAY if summary.day_type == DayType.HOLIDAY else DayType.FREE
        line_1 = status.holiday or t[status.absence or off]
        short = line_1
    else:
        line_1 = t["not_running"]
        short = line_1

    if target > 0:
        line_2 = t["today"].format(work=work, target=format_hhmm(target))
        progress = min(1.0, net / target)
    else:
        line_2 = t["today_no_target"].format(work=work)
        progress = 1.0 if net > 0 else 0.0

    if data.forgotten:
        line_3 = t["forgotten"]
    elif reached_at is not None:
        line_3 = t["reached" if reached else "reached_at"].format(time=_clock(reached_at))
    else:
        line_3 = t["saldo_week"].format(saldo=_signed(data.saldo_week))

    return {
        "kurz": short,
        "zeile_1": line_1,
        "zeile_2": line_2,
        "zeile_3": line_3,
        "text": " · ".join((line_1, line_2, line_3)),
        "eingestempelt": session is not None,
        "ort": session.location.value if session else None,
        "ort_text": t[session.location] if session else None,
        "seit": _clock(session.start) if session else None,
        "heute": work,
        "heute_h": round(net / 60, 2),
        "soll_h": round(target / 60, 2),
        "fortschritt": round(progress, 2),
        "soll_erreicht_um": _clock(reached_at),
        "soll_erreicht": reached,
        "saldo_woche": _signed(data.saldo_week),
        "saldo_woche_h": round(data.saldo_week / 60, 2),
        "tagestyp": summary.day_type.value,
        "ausstempeln_vergessen": data.forgotten,
        "modus": today_mode(data),
    }


# ---------------------------------------------------------------------------
# Scripts for the Companion app (service create_scripts)
# ---------------------------------------------------------------------------
SCRIPT_DOMAIN: Final = "script"
# object id -> (icon, location or None for "clock out", "status")
_SCRIPTS: Final = {
    "arbeitszeit_homeoffice": ("mdi:home-account", Location.HOMEOFFICE),
    "arbeitszeit_buero": ("mdi:office-building", Location.OFFICE),
    "arbeitszeit_dienstreise": ("mdi:airplane", Location.BUSINESS_TRIP),
    "arbeitszeit_feierabend": ("mdi:stop-circle-outline", "stop"),
    "arbeitszeit_status": ("mdi:briefcase-clock-outline", "status"),
}
_SCRIPT_TEXTS: Final = {
    "de": {
        "prefix": "Arbeitszeit",
        "start": "Einstempeln: {location}. Bestätigung kommt als Benachrichtigung.",
        "stop": "Feierabend",
        "stop_description": "Ausstempeln. Bestätigung kommt als Benachrichtigung.",
        "status": "Status",
        "status_description": "Heutige Arbeitszeit als Benachrichtigung.",
    },
    "en": {
        "prefix": "Working time",
        "start": "Clock in: {location}. A notification confirms it.",
        "stop": "Clock out",
        "stop_description": "Clock out. A notification confirms it.",
        "status": "Status",
        "status_description": "Today's working time as a notification.",
    },
}


def build_scripts(language: str | None) -> dict[str, dict[str, Any]]:
    """The scripts; they only call services, so renamed entities do not matter."""
    t = texts_for(language)
    st = _SCRIPT_TEXTS["de" if t is _TEXTS["de"] else "en"]
    scripts: dict[str, dict[str, Any]] = {}
    for object_id, (icon, kind) in _SCRIPTS.items():
        if isinstance(kind, Location):
            name = t[kind]
            description = st["start"].format(location=name)
            sequence: list[dict[str, Any]] = [
                {
                    "action": f"{DOMAIN}.start",
                    "data": {"ort": kind.value, "rueckmeldung": True},
                }
            ]
        elif kind == "stop":
            name, description = st["stop"], st["stop_description"]
            sequence = [{"action": f"{DOMAIN}.stop", "data": {"rueckmeldung": True}}]
        else:
            name, description = st["status"], st["status_description"]
            sequence = [
                {
                    "action": f"{DOMAIN}.status",
                    "data": {"benachrichtigen": True},
                    "response_variable": "status",
                },
                {"stop": "Status", "response_variable": "status"},
            ]
        scripts[object_id] = {
            "alias": f"{st['prefix']}: {name}",
            "description": description,
            "icon": icon,
            "mode": "single",
            "sequence": sequence,
        }
    return scripts


class ScriptsError(HomeAssistantError):
    """Writing or loading the scripts failed (translated in services.py)."""

    def __init__(self, key: str, error: str = "") -> None:
        """Remember the translation key."""
        super().__init__(error or key)
        self.key = key
        self.error = error


def _read(path: str) -> dict[str, Any]:
    if not os.path.isfile(path):
        return {}
    data = load_yaml(path)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise HomeAssistantError(f"{SCRIPT_CONFIG_PATH} is not a mapping")
    return data


def _write(path: str, data: dict[str, Any]) -> None:
    # dump first: an error must not truncate the file
    write_utf8_file_atomic(path, dump(data))


async def async_create_scripts(hass: HomeAssistant, language: str | None) -> dict[str, Any]:
    """Add the missing scripts to ``scripts.yaml`` like the script editor does.

    Existing scripts with the same key stay as they are. Raises ``ScriptsError``
    when the script integration is not loaded, the file cannot be read, or
    the scripts do not appear after the reload (``scripts.yaml`` not included).
    """
    # pylint: disable-next=import-outside-toplevel
    from homeassistant.components.script.config import async_validate_config_item

    if SCRIPT_DOMAIN not in hass.config.components:
        raise ScriptsError("scripts_not_loaded")
    scripts = build_scripts(language)
    for object_id, config in scripts.items():
        await async_validate_config_item(hass, object_id, config)

    path = hass.config.path(SCRIPT_CONFIG_PATH)
    try:
        current = await hass.async_add_executor_job(_read, path)
    except HomeAssistantError as err:
        raise ScriptsError("scripts_file_unreadable", str(err)) from err
    added = [key for key in scripts if key not in current]
    if added:
        await hass.async_add_executor_job(
            _write, path, {**current, **{key: scripts[key] for key in added}}
        )
        _LOGGER.info("Added the scripts %s to %s", ", ".join(added), SCRIPT_CONFIG_PATH)
    await hass.services.async_call(SCRIPT_DOMAIN, "reload", blocking=True)

    registry = er.async_get(hass)
    entity_ids = {
        key: registry.async_get_entity_id(SCRIPT_DOMAIN, SCRIPT_DOMAIN, key) for key in scripts
    }
    if missing := [key for key, entity_id in entity_ids.items() if entity_id is None]:
        raise ScriptsError("scripts_not_included", ", ".join(missing))
    return {
        "angelegt": added,
        "vorhanden": [key for key in scripts if key not in added],
        "skripte": list(entity_ids.values()),
    }
