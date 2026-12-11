"""Dashboard of the integration.

The dashboard is created once as a normal storage dashboard; afterwards it
belongs to the user (edit, rename, delete in Settings → Dashboards). It holds
no entity ids: the cards of the integration refer to entities by key
(``@work_today``) and resolve them at runtime, so renamed entity ids, names,
areas and languages keep working.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
from typing import Any

from homeassistant.auth.models import User
from homeassistant.components import websocket_api
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

DASHBOARD_URL_PATH = "arbeitszeit-steuer"
DASHBOARD_ICON = "mdi:briefcase-clock"
ISSUE_DASHBOARD = "dashboard_not_created"
ISSUE_SETTINGS_VIEW = "settings_view_missing"
STATE_DASHBOARD_CREATED = "dashboard_created"
SETTINGS_VIEW_PATH = "einstellungen"

_TEXTS = {
    "de": {
        "title": "Arbeitszeit",
        "today": "Heute",
        "balance": "Saldo",
        "tax": "Steuer",
        "switches": "Schalter",
        "working_time": "Arbeitszeit",
        "history": "Verlauf",
        "per_day": "Netto je Tag",
        "per_week": "Netto je Woche",
        "net": "Netto",
        "tax_current": "Laufendes Jahr",
        "tax_previous": "Vorjahr",
        "settings": "Einstellungen",
    },
    "en": {
        "title": "Working time",
        "today": "Today",
        "balance": "Balance",
        "tax": "Tax",
        "switches": "Switches",
        "working_time": "Working time",
        "history": "History",
        "per_day": "Net per day",
        "per_week": "Net per week",
        "net": "Net",
        "tax_current": "Current year",
        "tax_previous": "Previous year",
        "settings": "Settings",
    },
}

CARD_PREFIX = "custom:arbeitszeit-steuer-"


def _texts(language: str | None) -> dict[str, str]:
    return _TEXTS["de" if (language or "").lower().startswith("de") else "en"]


def _entity_card(card: dict[str, Any], **grid: Any) -> dict[str, Any]:
    """A standard card with @key references inside the wrapper card."""
    config: dict[str, Any] = {"type": f"{CARD_PREFIX}entity-card", "card": card}
    if grid:
        config["grid_options"] = grid
    return config


def _tile(key: str, name: str | None = None, **extra: Any) -> dict[str, Any]:
    card: dict[str, Any] = {"type": "tile", "entity": f"@{key}", **extra}
    if name:
        card["name"] = name
    return _entity_card(card, columns=6, rows=2 if extra.get("features") else 1)


def _heading(text: str) -> dict[str, Any]:
    return {"type": "heading", "heading": text}


def build_dashboard_config(language: str | None) -> dict[str, Any]:
    """Configuration of the dashboard (no entity ids, only @keys)."""
    t = _texts(language)
    statistics = {
        "type": "statistics-graph",
        "entities": [{"entity": "@work_today", "name": t["net"]}],
        "chart_type": "bar",
        "stat_types": ["change"],
    }
    today = {
        # first view without path: notifications link to /<url>/0
        "title": t["today"],
        "icon": "mdi:briefcase-clock-outline",
        "type": "sections",
        "max_columns": 3,
        "sections": [
            {
                "type": "grid",
                "cards": [
                    {"type": f"{CARD_PREFIX}status-card", "grid_options": {"columns": "full"}},
                    {
                        "type": f"{CARD_PREFIX}suggestions-card",
                        "grid_options": {"columns": "full"},
                    },
                ],
            },
            {
                "type": "grid",
                "cards": [
                    {
                        "type": f"{CARD_PREFIX}correction-card",
                        "grid_options": {"columns": "full"},
                    }
                ],
            },
            {
                "type": "grid",
                "cards": [
                    _heading(t["switches"]),
                    _tile("work_location", features=[{"type": "select-options"}]),
                    _tile("day_type_today", features=[{"type": "select-options"}]),
                    _tile("workday_today"),
                    _tile("forgotten"),
                    _tile("apple_home_homeoffice"),
                    _tile("apple_home_office"),
                    _tile("apple_home_business_trip"),
                ],
            },
        ],
    }
    balance = {
        "title": t["balance"],
        "path": "saldo",
        "icon": "mdi:chart-timeline-variant",
        "type": "sections",
        "max_columns": 2,
        "sections": [
            {
                "type": "grid",
                "cards": [
                    _heading(t["working_time"]),
                    _tile("work_week"),
                    _tile("saldo_week"),
                    _tile("work_month"),
                    _tile("saldo_month"),
                    _tile("work_year"),
                    _tile("saldo_year"),
                ],
            },
            {
                "type": "grid",
                "cards": [
                    _heading(t["history"]),
                    _entity_card(
                        {**statistics, "title": t["per_day"], "period": "day", "days_to_show": 31},
                        columns="full",
                    ),
                    _entity_card(
                        {
                            **statistics,
                            "title": t["per_week"],
                            "period": "week",
                            "days_to_show": 120,
                        },
                        columns="full",
                    ),
                ],
            },
        ],
    }
    tax = {
        "title": t["tax"],
        "path": "steuer",
        "icon": "mdi:scale-balance",
        "type": "sections",
        "max_columns": 2,
        "sections": [
            {
                "type": "grid",
                "cards": [
                    {
                        "type": f"{CARD_PREFIX}tax-card",
                        "year": year,
                        "grid_options": {"columns": "full"},
                    }
                ],
            }
            for year in ("current", "previous")
        ],
    }
    return {"title": t["title"], "views": [today, balance, tax, settings_view(language)]}


def settings_view(language: str | None) -> dict[str, Any]:
    """View with the settings card (also added later by a repair)."""
    return {
        "title": _texts(language)["settings"],
        "path": SETTINGS_VIEW_PATH,
        "icon": "mdi:cog",
        "type": "sections",
        "max_columns": 2,
        "sections": [
            {
                "type": "grid",
                "column_span": 2,
                "cards": [
                    {"type": f"{CARD_PREFIX}settings-card", "grid_options": {"columns": "full"}}
                ],
            }
        ],
    }


def dashboard_title(language: str | None) -> str:
    """Title of the dashboard in the sidebar."""
    return _texts(language)["title"]


async def _async_admin_user(hass: HomeAssistant) -> User:
    if (owner := await hass.auth.async_get_owner()) is not None:
        return owner
    users = [u for u in await hass.auth.async_get_users() if u.is_admin and u.is_active]
    users.sort(key=lambda u: u.system_generated)
    if not users:
        raise HomeAssistantError("No administrator to create the dashboard")
    return users[0]


async def _async_ws_call(hass: HomeAssistant, message: dict[str, Any]) -> Any:
    """Run a WebSocket command of the frontend as the owner.

    Lovelace keeps its dashboard collection private; the WebSocket command
    used by Settings → Dashboards is the stable way to create a dashboard.
    """
    user = await _async_admin_user(hass)
    result: asyncio.Future[Any] = hass.loop.create_future()

    def _send(msg: Any) -> None:
        if callable(msg):
            msg = msg()
        if isinstance(msg, (bytes, str)):
            msg = json.loads(msg)
        if result.done() or msg.get("id") != 1:
            return
        if msg.get("success"):
            result.set_result(msg.get("result"))
        else:
            error = msg.get("error") or {}
            result.set_exception(HomeAssistantError(error.get("message", str(error))))

    def _run() -> None:
        connection = websocket_api.ActiveConnection(
            logging.LoggerAdapter(_LOGGER, {"connid": DOMAIN}),  # type: ignore[arg-type]
            hass,
            _send,
            user,
            None,
            None,
        )
        connection.async_handle({"id": 1, **message})

    # own context: the connection sets context variables of the websocket API
    contextvars.copy_context().run(_run)
    return await asyncio.wait_for(result, 30)


async def async_create_dashboard(
    hass: HomeAssistant, url_path: str = DASHBOARD_URL_PATH, title: str | None = None
) -> dict[str, Any]:
    """Create the dashboard and store the configuration."""
    language = hass.config.language
    data = hass.data[LOVELACE_DATA]
    if url_path in data.dashboards:
        raise HomeAssistantError(f"Dashboard {url_path} exists")
    await _async_ws_call(
        hass,
        {
            "type": "lovelace/dashboards/create",
            "url_path": url_path,
            "title": title or dashboard_title(language),
            "icon": DASHBOARD_ICON,
            "show_in_sidebar": True,
            "require_admin": False,
        },
    )
    config = build_dashboard_config(language)
    await data.dashboards[url_path].async_save(config)
    ir.async_delete_issue(hass, DOMAIN, ISSUE_DASHBOARD)
    return config


def dashboard_exists(hass: HomeAssistant, url_path: str) -> bool:
    """Whether a dashboard with this URL exists."""
    data = hass.data.get(LOVELACE_DATA)
    return data is not None and url_path in data.dashboards


async def async_ensure_dashboard(hass: HomeAssistant, state: dict[str, Any]) -> bool:
    """Create the dashboard on the first setup; never again afterwards.

    Returns whether the state changed (to be saved). A failure leaves a repair
    issue with the way to do it by hand and is retried at the next start.
    """
    if state.get(STATE_DASHBOARD_CREATED):
        return False
    try:
        if dashboard_exists(hass, DASHBOARD_URL_PATH):
            _LOGGER.debug("Dashboard %s exists already", DASHBOARD_URL_PATH)
        else:
            await async_create_dashboard(hass)
    except Exception as err:
        _LOGGER.warning("Could not create the dashboard: %s", err)
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_DASHBOARD,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_DASHBOARD,
            translation_placeholders={"error": str(err)},
        )
        return False
    state[STATE_DASHBOARD_CREATED] = True
    return True


async def _async_stored_config(hass: HomeAssistant) -> tuple[Any, dict[str, Any]] | None:
    """The created dashboard and its stored configuration (``None`` if not there)."""
    data = hass.data.get(LOVELACE_DATA)
    if data is None or (dashboard := data.dashboards.get(DASHBOARD_URL_PATH)) is None:
        return None
    try:
        config = await dashboard.async_load(False)
    except HomeAssistantError:  # empty, or a YAML dashboard
        return None
    if not isinstance(config, dict):
        return None
    return dashboard, config


def _has_settings(config: dict[str, Any]) -> bool:
    return any(
        view.get("path") == SETTINGS_VIEW_PATH or f"{CARD_PREFIX}settings-card" in json.dumps(view)
        for view in config.get("views") or []
        if isinstance(view, dict)
    )


async def async_check_settings_view(hass: HomeAssistant, state: dict[str, Any]) -> None:
    """Offer the settings view for a dashboard created by an older version.

    The dashboard belongs to the user, so it is not changed silently: a
    fixable repair issue adds the view when confirmed.
    """
    stored = await _async_stored_config(hass) if state.get(STATE_DASHBOARD_CREATED) else None
    if stored is None or _has_settings(stored[1]):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_SETTINGS_VIEW)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_SETTINGS_VIEW,
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_SETTINGS_VIEW,
        translation_placeholders={"url_path": DASHBOARD_URL_PATH},
    )


async def async_add_settings_view(hass: HomeAssistant) -> bool:
    """Append the settings view to the created dashboard (``False``: not there)."""
    stored = await _async_stored_config(hass)
    if stored is None:
        return False
    dashboard, config = stored
    if not _has_settings(config):
        views = [*(config.get("views") or []), settings_view(hass.config.language)]
        await dashboard.async_save({**config, "views": views})
    return True
