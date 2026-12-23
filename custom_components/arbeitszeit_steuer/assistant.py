"""Stamp suggestions and notifications (iOS Companion app).

A detector proposes a stamp; the user answers with the buttons of the
notification (or the dashboard / ``respond_suggestion``). Buttons are only
sent while the person is at home, because the answer has to reach Home
Assistant over the local network; suggestions created away from home are
sent again with buttons when the person comes home.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import STATE_HOME
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import translation
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_PREFIX,
    CONF_CAR_ADDRESS_SENSOR,
    CONF_CAR_TRACKER,
    CONF_DASHBOARD_PATH,
    CONF_EVENING_ENABLED,
    CONF_EVENING_TIME,
    CONF_NOTIFY_SERVICE,
    CONF_PERSON,
    CONF_SUGGESTION_REMINDER_MINUTES,
    DAY_TYPE_LABELS,
    DOMAIN,
    EVENT_NOTIFICATION_ACTION,
    LOCATION_LABELS,
    DayType,
    Location,
    Source,
)
from .logic.sites import SitePeriod, place_key
from .logic.split import floor_minute
from .logic.time_input import format_hours_de, parse_time_input, parse_time_ranges
from .logic.travel import TripResult
from .models import OpenSession, Suggestion, SuggestionKind, SuggestionStatus, TripEntry
from .settings import parse_clock

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitCoordinator

_LOGGER = logging.getLogger(__name__)

# Answers (service values; notification buttons map to them)
ANSWER_CONFIRM: Final = "confirm"
ANSWER_MINUS: Final = "minus_5"
ANSWER_PLUS: Final = "plus_5"
ANSWER_PAUSE: Final = "pause"
ANSWER_FINISHED: Final = "finished"
ANSWER_STOP_NOW: Final = "stop_now"
ANSWER_NO_CAR: Final = "no_car"
ANSWER_IGNORE: Final = "ignore"
# only from notifications
ANSWER_TIME: Final = "time"
ANSWER_OTHER_LOCATION: Final = "other_location"
ANSWER_CANCEL: Final = "cancel"
ANSWER_RANGES: Final = "ranges"

# Minutes a suggested time moves per answer. The 15 minute answers are no longer
# offered, but existing automations may still send them to the service.
SHIFT_MINUTES: Final = {
    ANSWER_MINUS: -5,
    ANSWER_PLUS: 5,
    "minus_15": -15,
    "plus_15": 15,
}

ANSWERS: Final = (
    ANSWER_CONFIRM,
    *SHIFT_MINUTES,
    ANSWER_PAUSE,
    ANSWER_FINISHED,
    ANSWER_STOP_NOW,
    ANSWER_NO_CAR,
    ANSWER_IGNORE,
    ANSWER_TIME,
    ANSWER_OTHER_LOCATION,
    ANSWER_CANCEL,
    ANSWER_RANGES,
    *(loc.value for loc in Location),
)

# Button codes in the action identifier ARBZ_<CODE>_<short id>
_CODES: Final = {
    "CONFIRM": ANSWER_CONFIRM,
    "MINUS": ANSWER_MINUS,
    "PLUS": ANSWER_PLUS,
    "TIME": ANSWER_TIME,
    "LOCATION": ANSWER_OTHER_LOCATION,
    "IGNORE": ANSWER_IGNORE,
    "PAUSE": ANSWER_PAUSE,
    "FINISHED": ANSWER_FINISHED,
    "CANCEL": ANSWER_CANCEL,
    "STOPNOW": ANSWER_STOP_NOW,
    "NOCAR": ANSWER_NO_CAR,
    "RANGES": ANSWER_RANGES,
    "HO": Location.HOMEOFFICE.value,
    "OFFICE": Location.OFFICE.value,
    "TRIP": Location.BUSINESS_TRIP.value,
}
_CODE_FOR: Final = {answer: code for code, answer in _CODES.items()}

# Events: (short text, long text with {time})
EVENT_TEXTS: Final = {
    "laptop_online": ("Laptop online", "Laptop im Heimnetz online, du bist zu Hause."),
    "laptop_offline": ("Laptop offline", "Laptop seit {time} offline."),
    "zone_enter": ("Büro-Zone betreten", "Büro-Zone um {time} betreten."),
    "zone_leave": ("Büro-Zone verlassen", "Büro-Zone um {time} verlassen."),
    "home_arrive": ("Home-Zone erreicht", "Home-Zone um {time} erreicht."),
    "home_leave": ("Home-Zone verlassen", "Home-Zone um {time} verlassen."),
    "apple_home_leave": ("Apple Home: verlassen", "Apple Home meldet das Verlassen um {time}."),
}

_OVERRIDE_TITLES: Final = {
    DayType.VACATION: "Urlaubstag überschrieben",
    DayType.SICK: "Krankheitstag überschrieben",
    DayType.FREE: "Freier Tag überschrieben",
}

# streets named in the warning before the three-month limit
MAX_STREETS: Final = 4

SUPPRESS_START: Final = "start"
KEEP_DAYS: Final = 31
UNCONFIRMED_HINT: Final = (
    "Noch offen. Bleibt es bis abends offen, wird es als „unbestätigt“ protokolliert."
)
AWAY_HINT: Final = "Antworten im Dashboard; zu Hause kommt die Frage mit Buttons erneut."
# How a direct stamp was made (feedback notification)
_VIA: Final = {Source.APPLE_HOME: "Per Apple Home", Source.SERVICE: "Per Skript"}


def clock(value: datetime | None) -> str:
    """Local ``HH:MM``."""
    return dt_util.as_local(value).strftime("%H:%M") if value else "–"


def _join(parts: list[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " und " + parts[-1]


class SuggestionAssistant:
    """Creates suggestions, sends notifications and handles the answers."""

    def __init__(self, hass: HomeAssistant, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        self.hass = hass
        self.coordinator = coordinator
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self._evening_unsub: CALLBACK_TYPE | None = None
        self._forgotten_running = False

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    async def async_setup(self) -> None:
        """Register listeners and timers."""
        entry = self.coordinator.config_entry
        entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_NOTIFICATION_ACTION, self._handle_action_event)
        )
        entry.async_on_unload(self.coordinator.async_add_listener(self._on_update))
        entry.async_on_unload(self.coordinator.async_add_session_listener(self._on_session))
        entry.async_on_unload(
            async_track_time_change(self.hass, self._async_midnight, hour=0, minute=0, second=5)
        )
        self.async_reschedule()
        entry.async_on_unload(self._cancel_timers)
        await self._async_expire_old()
        for suggestion in self.open_suggestions():
            self._schedule_reminder(suggestion)

    @callback
    def async_reschedule(self) -> None:
        """(Re)register the evening check at the configured time."""
        if self._evening_unsub is not None:
            self._evening_unsub()
            self._evening_unsub = None
        settings = self.coordinator.settings
        if settings.get(CONF_EVENING_ENABLED):
            evening = parse_clock(settings.get(CONF_EVENING_TIME), dt_util.now().time())
            self._evening_unsub = async_track_time_change(
                self.hass,
                self._async_evening,
                hour=evening.hour,
                minute=evening.minute,
                second=0,
            )

    @callback
    def _cancel_timers(self) -> None:
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()
        if self._evening_unsub is not None:
            self._evening_unsub()
            self._evening_unsub = None

    # ------------------------------------------------------------------
    # Storage helpers
    # ------------------------------------------------------------------
    @property
    def _state(self) -> dict[str, Any]:
        return self.coordinator.storage.state

    def suggestions(self) -> list[Suggestion]:
        """All stored suggestions."""
        return self.coordinator.suggestions()

    def open_suggestions(self) -> list[Suggestion]:
        """Suggestions waiting for an answer."""
        return self.coordinator.open_suggestions()

    def get(self, suggestion_id: str) -> Suggestion | None:
        """Find a suggestion by full or short id."""
        for suggestion in self.suggestions():
            if suggestion.id == suggestion_id or suggestion.short_id == suggestion_id:
                return suggestion
        return None

    async def _async_store(self, suggestion: Suggestion) -> None:
        items = [s for s in self._state.get("suggestions", []) if s.get("id") != suggestion.id]
        items.append(suggestion.to_dict())
        self._state["suggestions"] = items
        await self.coordinator.storage.async_save_state()

    def _today(self) -> date:
        return dt_util.now().date()

    def _suppressed(self, detector: Source, what: str) -> bool:
        entry = self._state.get("suppressions", {}).get(detector.value, {})
        return entry.get(what) == self._today().isoformat()

    async def _async_suppress(self, detector: Source, what: str) -> None:
        suppressions = self._state.setdefault("suppressions", {})
        suppressions.setdefault(detector.value, {})[what] = self._today().isoformat()
        await self.coordinator.storage.async_save_state()

    def last_event(self, location: Location) -> tuple[datetime, str] | None:
        """Last "leave" event at a location (e.g. laptop offline)."""
        raw = self._state.get("last_events", {}).get(location.value)
        if not raw:
            return None
        at = dt_util.parse_datetime(raw["at"])
        return (at, raw["event"]) if at else None

    async def async_record_event(self, location: Location, event: str, at: datetime) -> None:
        """Remember the last event at a location."""
        self._state.setdefault("last_events", {})[location.value] = {
            "at": floor_minute(at).isoformat(),
            "event": event,
        }
        await self.coordinator.storage.async_save_state()

    def person_home(self) -> bool:
        """Whether the configured person is at home."""
        person = self.coordinator.settings.get(CONF_PERSON)
        state = self.hass.states.get(person) if person else None
        return state is not None and state.state == STATE_HOME

    # ------------------------------------------------------------------
    # Creating suggestions
    # ------------------------------------------------------------------
    async def async_suggest(
        self,
        kind: SuggestionKind,
        detector: Source,
        proposed_at: datetime,
        location: Location | None = None,
        *,
        event: str | None = None,
        event_at: datetime | None = None,
        previous_end: datetime | None = None,
        previous_event: str | None = None,
        detail: str | None = None,
        session_id: str | None = None,
    ) -> Suggestion | None:
        """Create a suggestion and send it (``None`` if suppressed)."""
        today = self._today()
        if kind == SuggestionKind.START:
            if not self.coordinator.workday.status(today).is_workday:
                return None
            if self._suppressed(detector, SUPPRESS_START):
                return None
        for other in self.open_suggestions():
            if other.kind == kind and other.detector == detector and other.location == location:
                await self._async_finish(other, SuggestionStatus.OBSOLETE)
        suggestion = Suggestion(
            kind=kind,
            day=today,
            detector=detector,
            proposed_at=floor_minute(proposed_at),
            location=location,
            event=event,
            event_at=floor_minute(event_at or proposed_at),
            previous_end=floor_minute(previous_end) if previous_end else None,
            previous_event=previous_event,
            detail=detail,
            session_id=session_id,
        )
        await self._async_store(suggestion)
        await self._async_notify(suggestion)
        self._schedule_reminder(suggestion)
        self.coordinator.publish()
        return suggestion

    def _schedule_reminder(self, suggestion: Suggestion) -> None:
        if suggestion.kind not in (SuggestionKind.START, SuggestionKind.STOP):
            return
        if suggestion.reminded or suggestion.status != SuggestionStatus.OPEN:
            return
        minutes = int(self.coordinator.settings.get(CONF_SUGGESTION_REMINDER_MINUTES, 0) or 0)
        if minutes <= 0:
            return
        due = suggestion.created + timedelta(minutes=minutes)
        delay = max(0.0, (due - dt_util.utcnow()).total_seconds())

        async def _remind(_now: datetime) -> None:
            self._timers.pop(suggestion.id, None)
            current = self.get(suggestion.id)
            if current is None or current.status != SuggestionStatus.OPEN or current.reminded:
                return
            current.reminded = True
            current.awaiting = None
            await self._async_store(current)
            await self._async_notify(current)

        if (old := self._timers.pop(suggestion.id, None)) is not None:
            old()
        self._timers[suggestion.id] = async_call_later(self.hass, delay, _remind)

    # ------------------------------------------------------------------
    # Notification content
    # ------------------------------------------------------------------
    def _action(
        self,
        suggestion: Suggestion,
        answer: str,
        title: str,
        *,
        text_input: str | None = None,
    ) -> dict[str, Any]:
        action: dict[str, Any] = {
            "action": f"{ACTION_PREFIX}_{_CODE_FOR[answer]}_{suggestion.short_id}",
            "title": title,
        }
        if text_input is not None:
            action.update(
                {
                    "behavior": "textInput",
                    "textInputButtonTitle": "OK",
                    "textInputPlaceholder": text_input,
                }
            )
        return action

    def _adjust(self, s: Suggestion) -> list[dict[str, Any]]:
        return [
            self._action(s, ANSWER_CONFIRM, f"Bestätigen ({clock(s.proposed_at)})"),
            self._action(s, ANSWER_MINUS, "−5 min"),
            self._action(s, ANSWER_PLUS, "+5 min"),
            self._action(s, ANSWER_TIME, "Andere Zeit …", text_input="8:05"),
        ]

    def _event_text(self, s: Suggestion, long: bool = True) -> str:
        texts = EVENT_TEXTS.get(s.event or "")
        if texts is None:
            return ""
        return texts[1].format(time=clock(s.event_at)) if long else texts[0]

    def _is_switch(self, s: Suggestion, current: OpenSession | None) -> bool:
        return (
            s.kind == SuggestionKind.START
            and current is not None
            and s.location is not None
            and current.location != s.location
        )

    def describe(self, s: Suggestion) -> str:
        """Short text of a suggestion (title of the notification)."""
        return self.content(s)[0]

    def plain_title(self, s: Suggestion) -> str:
        """What was suggested, without the state of the notification.

        For past suggestions: no reminder prefix, no reply error and no
        reference to the session that is running now.
        """
        return self._main_title(s, None)

    def card_content(self, s: Suggestion) -> dict[str, Any]:
        """Message and answers of a suggestion for the suggestions card."""
        _title, message, actions = self.content(s)
        prefix = f"{ACTION_PREFIX}_"
        suffix = f"_{s.short_id}"
        answers = []
        for action in actions:
            code = action["action"].removeprefix(prefix).removesuffix(suffix)
            answers.append(
                {
                    "antwort": _CODES[code],
                    "titel": action["title"],
                    "eingabe": action.get("textInputPlaceholder"),
                }
            )
        return {"nachricht": message, "antworten": answers}

    def content(self, s: Suggestion) -> tuple[str, str, list[dict[str, Any]]]:
        """Title, message and buttons of a suggestion."""
        t = clock(s.proposed_at)
        loc = LOCATION_LABELS[s.location] if s.location else ""
        current = self.coordinator.open_session
        ignore = self._action(s, ANSWER_IGNORE, "Ignorieren")
        cancel = self._action(s, ANSWER_CANCEL, "Abbrechen")
        laptop_stop = s.kind == SuggestionKind.STOP and s.detector == Source.LAPTOP

        if s.awaiting == "location":
            return (
                f"Welcher Ort ab {t}?",
                "Die Uhrzeit bleibt erhalten.",
                [self._action(s, loc_.value, LOCATION_LABELS[loc_]) for loc_ in Location]
                + [cancel],
            )
        if s.awaiting == "end_choice":
            return (
                f"Ende {t}: Pause oder Feierabend?",
                "Pause: Kommt der Laptop zurück, fragt HA wieder. "
                "Feierabend: heute keine Nachfrage mehr.",
                [
                    self._action(s, ANSWER_PAUSE, "Pause"),
                    self._action(s, ANSWER_FINISHED, "Feierabend"),
                    cancel,
                ],
            )
        if s.awaiting == "ranges_error":
            return (
                f"„{s.invalid_input}“ ist kein gültiger Zeitraum",
                "Format: 8:00-12:00, 12:30-16:45. Das Original bleibt im Protokoll.",
                [
                    self._action(
                        s,
                        ANSWER_RANGES,
                        "Zeiten korrigieren …",
                        text_input="8:00-12:00, 12:30-16:45",
                    )
                ],
            )
        if s.awaiting == "time_error":
            main_title = self._main_title(s, current)
            return (
                f"„{s.invalid_input}“ ist keine Uhrzeit",
                f"Bitte erneut eingeben. Der Vorschlag bleibt: {main_title.rstrip('?')}.",
                [
                    self._action(s, ANSWER_CONFIRM, f"Bestätigen ({t})")
                    if not laptop_stop
                    else self._action(s, ANSWER_FINISHED, f"Feierabend ({t})"),
                    self._action(s, ANSWER_TIME, "Andere Zeit …", text_input="8:05"),
                    ignore,
                ],
            )

        title = self._main_title(s, current)
        if s.kind == SuggestionKind.START:
            if self._is_switch(s, current):
                assert current is not None
                end = s.previous_end or s.proposed_at
                reason = (
                    f" ({EVENT_TEXTS[s.previous_event][0]})"
                    if s.previous_event in EVENT_TEXTS
                    else ""
                )
                message = (
                    f"Läuft: {LOCATION_LABELS[current.location]} seit {clock(current.start)}. "
                    f"Sie endet um {clock(end)}{reason}."
                )
                actions = [*self._adjust(s), ignore]
            else:
                if s.event_at and s.proposed_at != s.event_at:
                    message = (
                        f"Angepasst. Ereignis war: {self._event_text(s, False)} "
                        f"um {clock(s.event_at)}."
                    )
                else:
                    message = self._event_text(s)
                actions = [
                    *self._adjust(s),
                    self._action(s, ANSWER_OTHER_LOCATION, "Anderer Ort"),
                    ignore,
                ]
            if s.location == Location.OFFICE:
                message = f"{message} {self._car_arrival_text()}".strip()
        elif s.kind == SuggestionKind.STOP:
            if laptop_stop:
                message = (
                    self._event_text(s)
                    if s.proposed_at == s.event_at
                    else f"Ende {t}. Ereignis war: Laptop offline um {clock(s.event_at)}."
                )
                actions = [
                    self._action(s, ANSWER_PAUSE, "Pause"),
                    self._action(s, ANSWER_FINISHED, "Feierabend"),
                    self._action(s, ANSWER_TIME, "Andere Zeit …", text_input="12:45"),
                    ignore,
                ]
            elif s.location == Location.BUSINESS_TRIP:
                message = self._event_text(s)
                actions = [*self._adjust(s), ignore]
            else:
                message = self._event_text(s)
                actions = [*self._adjust(s), self._action(s, ANSWER_PAUSE, "Pause"), ignore]
        elif s.kind == SuggestionKind.FORGOTTEN:
            if s.event:
                message = (
                    f"{loc}. Letztes Ereignis: {self._event_text(s, False)} um {clock(s.event_at)}."
                )
                actions = [self._action(s, ANSWER_CONFIRM, f"Feierabend um {clock(s.event_at)}")]
            else:
                message = f"{loc}. Nach dem Start wurde kein Ereignis erkannt."
                actions = []
            actions += [
                self._action(s, ANSWER_TIME, "Andere Zeit …", text_input="16:45"),
                self._action(s, ANSWER_STOP_NOW, "Jetzt beenden"),
                ignore,
            ]
        else:  # evening
            message, car_used = self._evening_message(s.day)
            actions = [self._action(s, ANSWER_CONFIRM, "Stimmt")]
            if car_used:
                actions.append(self._action(s, ANSWER_NO_CAR, "Ohne Dienstwagen (Rad)"))
            actions.append(
                self._action(
                    s, ANSWER_RANGES, "Zeiten korrigieren …", text_input="8:00-12:00, 12:30-16:45"
                )
            )

        if s.reminded and s.kind in (SuggestionKind.START, SuggestionKind.STOP):
            title = f"Erinnerung: {title}"
            message = UNCONFIRMED_HINT
            if laptop_stop:
                actions = [
                    self._action(s, ANSWER_PAUSE, "Pause"),
                    self._action(s, ANSWER_FINISHED, "Feierabend"),
                    self._action(s, ANSWER_TIME, "Andere Zeit …", text_input="12:45"),
                    ignore,
                ]
            else:
                actions = [
                    self._action(s, ANSWER_CONFIRM, f"Bestätigen ({t})"),
                    self._action(s, ANSWER_TIME, "Andere Zeit …", text_input="8:05"),
                    ignore,
                ]
        return title, message, actions

    def _main_title(self, s: Suggestion, current: OpenSession | None) -> str:
        t = clock(s.proposed_at)
        loc = LOCATION_LABELS[s.location] if s.location else ""
        if s.kind == SuggestionKind.START:
            if self._is_switch(s, current):
                return f"Wechsel zu {loc} ab {t}?"
            return f"{loc} ab {t}?"
        if s.kind == SuggestionKind.STOP:
            if s.detector == Source.LAPTOP:
                return "Pause oder Feierabend?"
            if s.location == Location.BUSINESS_TRIP:
                return f"Dienstreise beendet um {t}?"
            return f"Feierabend um {t}?"
        if s.kind == SuggestionKind.FORGOTTEN:
            start = current.start if current else s.proposed_at
            return f"Noch eingestempelt seit {clock(start)}"
        summary = self.coordinator.ledger.summarize(s.day, self.coordinator.settings.day_settings)
        hours = format_hours_de(summary.net_minutes)
        return f"Heute: {DAY_TYPE_LABELS[summary.day_type]}, {hours} – stimmt das?"

    def _evening_message(self, day: date) -> tuple[str, bool]:
        summary = self.coordinator.ledger.summarize(day, self.coordinator.settings.day_settings)
        ranges = _join([f"{clock(span.start)}–{clock(span.end)}" for span in summary.sessions])
        car_used = summary.day_type == DayType.OFFICE and bool(summary.company_car_used)
        if summary.day_type == DayType.OFFICE:
            ranges += ", mit Dienstwagen" if car_used else ", ohne Dienstwagen"
        return f"{ranges}.", car_used

    def _car_arrival_text(self) -> str:
        if not self.coordinator.settings.get(CONF_CAR_TRACKER):
            return ""
        arrival = self.coordinator.ledger.car_arrival(self._today())
        if arrival is None:
            return "Dienstwagen-Ankunft im Büro noch nicht erkannt."
        return f"Dienstwagen angekommen um {clock(arrival)}."

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------
    def _notify_target(self) -> tuple[str, str] | None:
        service = self.coordinator.settings.get(CONF_NOTIFY_SERVICE)
        if not service or "." not in service:
            return None
        domain, name = service.split(".", 1)
        return domain, name

    async def _async_send(self, data: dict[str, Any]) -> None:
        target = self._notify_target()
        if target is None:
            return
        try:
            await self.hass.services.async_call(target[0], target[1], data, blocking=False)
        except HomeAssistantError as err:
            _LOGGER.warning("Sending the notification failed: %s", err)

    def _tag(self, s: Suggestion) -> str:
        return f"arbz_{s.short_id}"

    def _url(self) -> str | None:
        return self.coordinator.settings.get(CONF_DASHBOARD_PATH)

    async def _async_notify(self, s: Suggestion) -> None:
        title, message, actions = self.content(s)
        data: dict[str, Any] = {"tag": self._tag(s), "group": "arbeitszeit"}
        if url := self._url():
            data["url"] = url
        if actions and self.person_home():
            data["actions"] = actions
            s.actionable = True
        else:
            s.actionable = False
            if actions:
                message = f"{message}\n{AWAY_HINT}"
        await self._async_store(s)
        await self._async_send({"title": title, "message": message, "data": data})
        self.coordinator.publish()  # cards show the changed buttons

    async def _async_clear(self, s: Suggestion) -> None:
        await self._async_send({"message": "clear_notification", "data": {"tag": self._tag(s)}})

    async def async_info(self, title: str, message: str, tag: str = "arbz_info") -> None:
        """Notification without buttons, with a link to the dashboard."""
        data: dict[str, Any] = {"tag": tag, "group": "arbeitszeit"}
        if url := self._url():
            data["url"] = url
        await self._async_send({"title": title, "message": message, "data": data})

    # ------------------------------------------------------------------
    # Answers
    # ------------------------------------------------------------------
    async def _handle_action_event(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        parts = action.split("_")
        if len(parts) != 3 or parts[0] != ACTION_PREFIX or parts[1] not in _CODES:
            return
        suggestion = self.get(parts[2])
        if suggestion is None or suggestion.status != SuggestionStatus.OPEN:
            return
        try:
            await self.async_answer(
                suggestion, _CODES[parts[1]], reply_text=event.data.get("reply_text")
            )
        except HomeAssistantError as err:
            await self.async_info("Konnte nicht stempeln", await self._error_text(err))

    async def _error_text(self, err: HomeAssistantError) -> str:
        key = getattr(err, "translation_key", None)
        if key:
            texts = await translation.async_get_translations(
                self.hass, "de", "exceptions", [DOMAIN]
            )
            template = texts.get(f"component.{DOMAIN}.exceptions.{key}.message")
            if template:
                return template.format(**(getattr(err, "translation_placeholders", None) or {}))
        return str(err) or "Unbekannter Fehler."

    async def async_respond(
        self,
        suggestion_id: str | None,
        answer: str,
        at: datetime | None = None,
        text: str | None = None,
    ) -> Suggestion:
        """Answer from the service or a card (latest open suggestion if no id).

        ``text`` is the text input of a button (time, time ranges) like in the
        notification; for ``time`` the time of ``at`` is used without a text.
        """
        if suggestion_id:
            suggestion = self.get(suggestion_id)
            if suggestion is None or suggestion.status != SuggestionStatus.OPEN:
                raise _error("unknown_suggestion", suggestion_id=suggestion_id)
        else:
            open_items = sorted(self.open_suggestions(), key=lambda s: s.created)
            if not open_items:
                raise _error("no_open_suggestion")
            suggestion = open_items[-1]
        if answer == ANSWER_TIME and text is None and at is not None:
            text = dt_util.as_local(at).strftime("%H:%M")
        if answer in (ANSWER_TIME, ANSWER_RANGES):
            await self.async_answer(suggestion, answer, reply_text=text)
        else:
            await self.async_answer(suggestion, answer, at=at)
        return suggestion

    async def async_answer(
        self,
        s: Suggestion,
        answer: str,
        *,
        at: datetime | None = None,
        reply_text: str | None = None,
    ) -> None:
        """Handle an answer to a suggestion."""
        if answer in SHIFT_MINUTES and s.kind in (
            SuggestionKind.START,
            SuggestionKind.STOP,
        ):
            s.proposed_at += timedelta(minutes=SHIFT_MINUTES[answer])
            s.awaiting = None
            await self._async_notify(s)
            return
        if answer == ANSWER_CANCEL:
            s.awaiting = None
            s.invalid_input = None
            await self._async_notify(s)
            return
        if answer == ANSWER_IGNORE:
            if s.kind == SuggestionKind.START:
                await self._async_suppress(s.detector, SUPPRESS_START)
            await self._async_finish(s, SuggestionStatus.IGNORED)
            return
        if answer == ANSWER_TIME:
            parsed = parse_time_input(reply_text)
            if parsed is None:
                s.awaiting = "time_error"
                s.invalid_input = (reply_text or "").strip()
                await self._async_notify(s)
                return
            at = self.coordinator.combine(s.day, parsed)
            if s.kind == SuggestionKind.STOP and s.detector == Source.LAPTOP:
                s.proposed_at = at
                s.awaiting = "end_choice"
                s.invalid_input = None
                await self._async_notify(s)
                return
            answer = ANSWER_FINISHED if s.kind != SuggestionKind.START else ANSWER_CONFIRM

        match s.kind:
            case SuggestionKind.START:
                await self._answer_start(s, answer, at)
            case SuggestionKind.STOP:
                await self._answer_stop(s, answer, at)
            case SuggestionKind.FORGOTTEN:
                await self._answer_forgotten(s, answer, at)
            case SuggestionKind.EVENING:
                await self._answer_evening(s, answer, reply_text)

    async def _answer_start(self, s: Suggestion, answer: str, at: datetime | None) -> None:
        if answer == ANSWER_OTHER_LOCATION:
            s.awaiting = "location"
            await self._async_notify(s)
            return
        if answer in {loc.value for loc in Location}:
            s.location = Location(answer)
        elif answer != ANSWER_CONFIRM:
            raise _error("answer_not_possible", answer=answer)
        assert s.location is not None
        start = at or s.proposed_at
        await self._async_finish(s, SuggestionStatus.CONFIRMED, clear=False)
        try:
            await self.coordinator.async_start(
                s.location, start, s.detector, previous_end=s.previous_end
            )
        except HomeAssistantError:
            s.status = SuggestionStatus.OPEN
            await self._async_store(s)
            raise
        await self._async_clear(s)

    async def _answer_stop(self, s: Suggestion, answer: str, at: datetime | None) -> None:
        if answer not in (ANSWER_CONFIRM, ANSWER_FINISHED, ANSWER_PAUSE):
            raise _error("answer_not_possible", answer=answer)
        await self._async_stop(s, at or s.proposed_at, finished=answer != ANSWER_PAUSE)

    async def _answer_forgotten(self, s: Suggestion, answer: str, at: datetime | None) -> None:
        if answer == ANSWER_STOP_NOW:
            await self._async_stop(s, dt_util.now(), finished=False)
        elif answer in (ANSWER_CONFIRM, ANSWER_FINISHED):
            end = at or (s.event_at if s.event else None)
            if end is None:
                raise _error("answer_not_possible", answer=answer)
            await self._async_stop(s, end, finished=False)
        else:
            raise _error("answer_not_possible", answer=answer)

    async def _async_stop(self, s: Suggestion, end: datetime, finished: bool) -> None:
        await self._async_finish(s, SuggestionStatus.CONFIRMED, clear=False)
        try:
            await self.coordinator.async_stop(end, s.detector)
        except HomeAssistantError:
            s.status = SuggestionStatus.OPEN
            await self._async_store(s)
            raise
        if finished:
            await self._async_suppress(s.detector, SUPPRESS_START)
        await self._async_clear(s)

    async def _answer_evening(self, s: Suggestion, answer: str, reply_text: str | None) -> None:
        if answer == ANSWER_CONFIRM:
            pass
        elif answer == ANSWER_NO_CAR:
            await self.coordinator.async_set_day_type(
                s.day, company_car_used=False, source=Source.EVENING
            )
        elif answer == ANSWER_RANGES:
            ranges = parse_time_ranges(reply_text)
            if ranges is None:
                s.awaiting = "ranges_error"
                s.invalid_input = (reply_text or "").strip()
                await self._async_notify(s)
                return
            await self.coordinator.async_replace_day(
                s.day, ranges, source=Source.EVENING, reason="Abendfrage"
            )
        else:
            raise _error("answer_not_possible", answer=answer)
        await self._async_finish(s, SuggestionStatus.CONFIRMED)

    async def _async_finish(
        self, s: Suggestion, status: SuggestionStatus, clear: bool = True
    ) -> None:
        s.status = status
        s.awaiting = None
        await self._async_store(s)
        if (cancel := self._timers.pop(s.id, None)) is not None:
            cancel()
        if clear:
            await self._async_clear(s)
        self.coordinator.publish()

    # ------------------------------------------------------------------
    # Reactions to changes
    # ------------------------------------------------------------------
    @callback
    def _on_session(self, event: str, location: Location, at: datetime, source: Source) -> None:
        self.hass.async_create_task(self._async_after_session(event, at))

    async def _async_after_session(self, event: str, at: datetime) -> None:
        current = self.coordinator.open_session
        for s in self.open_suggestions():
            obsolete = (
                (
                    s.kind == SuggestionKind.START
                    and current is not None
                    and current.location == s.location
                )
                or (
                    s.kind == SuggestionKind.STOP
                    and (current is None or current.location != s.location)
                )
                or (
                    s.kind == SuggestionKind.FORGOTTEN
                    and (current is None or current.id != s.session_id)
                )
            )
            if obsolete:
                await self._async_finish(s, SuggestionStatus.OBSOLETE)
        if event == "stop":
            await self._async_override_hint(dt_util.as_local(at).date())

    async def _async_override_hint(self, day: date) -> None:
        summary = self.coordinator.ledger.summarize(day, self.coordinator.settings.day_settings)
        if summary.overridden_day_type is None:
            return
        notified = self._state.setdefault("notified", {})
        key = f"override_{day.isoformat()}"
        if notified.get(key):
            return
        notified[key] = True
        await self.coordinator.storage.async_save_state()
        sessions = _join([f"{clock(s.start)}–{clock(s.end)}" for s in summary.sessions])
        label = DAY_TYPE_LABELS[summary.overridden_day_type]
        await self.async_info(
            _OVERRIDE_TITLES.get(summary.overridden_day_type, f"{label} überschrieben"),
            f"Der {day.strftime('%d.%m.')} war als {label} eingetragen. Durch die Sitzung "
            f"{sessions} zählt er jetzt als {DAY_TYPE_LABELS[summary.day_type]}-Tag.",
            tag=f"arbz_override_{day.isoformat()}",
        )

    @callback
    def _on_update(self) -> None:
        data = self.coordinator.data
        if data is None or not data.forgotten or data.open_session is None:
            return
        if self._forgotten_running:
            return
        session_id = data.open_session.id
        if any(
            s.kind == SuggestionKind.FORGOTTEN and s.session_id == session_id
            for s in self.suggestions()
        ):
            return
        # An open stop suggestion already asks for the end of this session
        if any(
            s.kind == SuggestionKind.STOP and s.location == data.open_session.location
            for s in self.open_suggestions()
        ):
            return
        self._forgotten_running = True
        self.hass.async_create_task(self._async_forgotten(data.open_session))

    async def _async_forgotten(self, session: OpenSession) -> None:
        try:
            last = self.last_event(session.location)
            event, event_at = None, None
            if last is not None and last[0] >= session.start:
                event_at, event = last
            await self.async_suggest(
                SuggestionKind.FORGOTTEN,
                Source.REMINDER,
                event_at or dt_util.now(),
                session.location,
                event=event,
                event_at=event_at,
                session_id=session.id,
            )
        finally:
            self._forgotten_running = False

    async def _async_evening(self, _now: datetime) -> None:
        today = self._today()
        if self.coordinator.open_session is not None:
            return
        if not self.coordinator.ledger.sessions(today):
            return
        if any(s.kind == SuggestionKind.EVENING and s.day == today for s in self.suggestions()):
            return
        await self.async_suggest(SuggestionKind.EVENING, Source.EVENING, dt_util.now())

    async def async_person_home(self) -> None:
        """Send suggestions created while away again, now with buttons."""
        for s in self.open_suggestions():
            if not s.actionable:
                await self._async_notify(s)

    async def _async_midnight(self, _now: datetime) -> None:
        await self._async_expire_old()
        self.coordinator.publish()

    async def _async_expire_old(self) -> None:
        """Open suggestions of past days become "unbestätigt"; prune old ones."""
        today = self._today()
        for s in self.open_suggestions():
            if s.day < today:
                await self._async_finish(s, SuggestionStatus.EXPIRED)
        cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
        items = self._state.get("suggestions", [])
        kept = [raw for raw in items if raw.get("day", "") >= cutoff]
        if len(kept) != len(items):
            self._state["suggestions"] = kept
            await self.coordinator.storage.async_save_state()

    # ------------------------------------------------------------------
    # Feedback for direct stamps
    # ------------------------------------------------------------------
    async def async_stamp_feedback(
        self,
        event: str,
        location: Location,
        source: Source = Source.APPLE_HOME,
        at: datetime | None = None,
    ) -> None:
        """Info after a direct stamp (Apple Home switch or script, with car times).

        ``at`` is the stop time (default: now). A session that started and
        stopped within the same minute leaves no journal entry to read it from.
        """
        data = self.coordinator.data
        loc = LOCATION_LABELS[location]
        car = self.coordinator.settings.get(CONF_CAR_TRACKER)
        today = self._today()
        ledger = self.coordinator.ledger
        via = _VIA.get(source, _VIA[Source.SERVICE])
        if event == "start":
            session = self.coordinator.open_session
            title = f"{loc} ab {clock(session.start if session else None)} gestempelt"
            message = f"{via}."
            if location == Location.OFFICE and car:
                message += " " + self._car_arrival_text()
        else:
            summary = data.today
            title = f"Feierabend {clock(at or dt_util.now())} gestempelt"
            hours = format_hours_de(summary.net_minutes)
            message = f"{via} · heute {hours}."
            if location == Location.OFFICE and car:
                arrival, departure = ledger.car_arrival(today), ledger.car_departure(today)
                if arrival and departure:
                    message += f" Dienstwagen im Büro: {clock(arrival)}–{clock(departure)}."
                elif arrival:
                    message += f" Dienstwagen angekommen um {clock(arrival)}."
        await self.async_info(title, f"{message} Anpassen im Dashboard.", tag="arbz_stamp")

    async def async_not_running_feedback(self) -> None:
        """Answer to "Feierabend" from a script when no session is running."""
        hours = format_hours_de(self.coordinator.data.today.net_minutes)
        await self.async_info(
            "Nicht eingestempelt",
            f"Es läuft keine Sitzung · heute {hours}. Anpassen im Dashboard.",
            tag="arbz_stamp",
        )

    async def async_trip_feedback(self, entry: TripEntry, result: TripResult) -> None:
        """Info after a business trip was recorded (return home)."""
        places = trip_places(entry)
        missing = not places and self.coordinator.settings.get(CONF_CAR_ADDRESS_SENSOR)
        texts = trip_texts(result, places, "Ort nicht erkannt." if missing else "")
        await self.async_info(*texts, tag="arbz_trip_done")

    async def async_site_warning(self, period: SitePeriod) -> bool:
        """Warning before the three months at a place end; False without a notify service."""
        if self._notify_target() is None:
            return False
        await self.async_info(*site_warning_texts(period), tag="arbz_site_limit")
        return True

    async def async_status_notification(self, info: dict[str, Any]) -> bool:
        """Send today's status (``companion.status_info``); False without a notify service."""
        if self._notify_target() is None:
            return False
        await self.async_info(
            info["zeile_1"], f"{info['zeile_2']}\n{info['zeile_3']}", "arbz_status"
        )
        return True


def euro(value: Any) -> str:
    """German money format: 1234.5 → "1.234,50 €"."""
    text = f"{float(value):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{text} €"


def _date_range(result: TripResult) -> str:
    first = dt_util.as_local(result.start).date()
    last = dt_util.as_local(result.end).date()
    if first == last:
        return first.strftime("%d.%m.")
    if first.month == last.month and first.year == last.year:
        return f"{first.strftime('%d.')}–{last.strftime('%d.%m.')}"
    return f"{first.strftime('%d.%m.')}–{last.strftime('%d.%m.')}"


def join_words(words: Sequence[str]) -> str:
    """German list: "A", "A und B", "A, B und C"."""
    if len(words) < 2:
        return "".join(words)
    return f"{', '.join(words[:-1])} und {words[-1]}"


def trip_places(entry: TripEntry) -> list[str]:
    """Different places of a trip in the order they were visited."""
    places: dict[str, str] = {}
    for _day, place in sorted((entry.places or {}).items()):
        places.setdefault(place_key(place), place)
    return list(places.values())


def _breakfast_text(result: TripResult) -> str:
    """Cut for provided meals: "Frühstück 2× 5,60 € = −11,20 €"."""
    cuts = [d for d in result.days if d.cut > 0]
    total = f"−{euro(result.cut)}"
    if any(d.meals != "f" for d in cuts):
        return f"Mahlzeiten {total}"
    if len(cuts) > 1 and len({d.cut for d in cuts}) == 1:
        return f"Frühstück {len(cuts)}× {euro(cuts[0].cut)} = {total}"
    return f"Frühstück {total}"


def trip_texts(result: TripResult, places: Sequence[str] = (), hint: str = "") -> tuple[str, str]:
    """Title and message about a recorded business trip."""
    title = f"Dienstreise {_date_range(result)} erfasst"
    times = f"{clock(result.start)} bis {clock(result.end)}"
    where = f" in {join_words(places)}" if places else ""
    counted = [d for d in result.days if d.allowance > 0]
    expired = sum(1 for d in result.days if d.expired)
    closing = f"{hint} Anpassen im Dashboard.".lstrip()
    if result.overnight:
        kind = f"Mehrtägig{where}, {times}"
        amounts = [euro(d.allowance).replace(",00", "") for d in counted]
    else:
        minutes = int((result.end - result.start).total_seconds() // 60)
        kind = f"Eintägig{where}, {times} ({format_hours_de(minutes)})"
        amounts = [euro(d.allowance) for d in counted]
    if not counted:
        reason = "Dreimonatsfrist abgelaufen" if expired else "unter 8 h"
        return title, f"{kind}: {reason}, keine Verpflegungspauschale. {closing}"
    if result.cut > 0:
        text = (
            f"Pauschalen {' + '.join(amounts)}, {_breakfast_text(result)}, "
            f"zusammen {euro(result.net)}"
        )
    elif len(amounts) > 1:
        text = f"Pauschalen {' + '.join(amounts)} = {euro(result.net)}"
    else:
        text = f"Pauschale {euro(result.net)}"
    if result.net > 0 and result.reimbursed >= result.net:
        text += " (vom Arbeitgeber erstattet)"
    elif result.reimbursed > 0:
        text += f", erstattet {euro(result.reimbursed)}, absetzbar {euro(result.deductible)}"
    else:
        text += " (absetzbar)"
    if expired:
        days = "1 Tag" if expired == 1 else f"{expired} Tage"
        text += f". Dreimonatsfrist abgelaufen: {days} ohne Pauschale"
    return title, f"{kind}. {text}. {closing}"


def site_warning_texts(period: SitePeriod) -> tuple[str, str]:
    """Title and message before the three months at a place end."""
    title = f"{period.place}: Dreimonatsfrist endet am {period.end:%d.%m.}"
    message = "Danach gibt es keine Verpflegungspauschale mehr."
    if len(period.streets) > 1:
        shown = ", ".join(period.streets[:MAX_STREETS])
        more = " u. a." if len(period.streets) > MAX_STREETS else "."
        message += f" Besucht: {shown}{more} Verschiedene Kunden? Dann im Dashboard trennen."
    return title, message


def _error(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders
    )
