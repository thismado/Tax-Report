"""Automatic capture of business trips (departure and return home).

A trip is the time away from home for a business trip, not the working time:

* It begins when a business trip session starts while the person is away.
  The departure is the time of leaving home today; with an office session in
  between, the end of that session (the trip starts at the office); otherwise
  the start of the session.
* If the person is still at home, the trip begins when they leave home while
  the business trip session is running.
* It ends when the person arrives home. Sessions in between (e.g. clocked out
  in the hotel) do not end it, so a trip with overnight stays is one trip.
* A trip still open while the person is at home (missed event, restart) is
  closed at the time the person came home.
"""

from __future__ import annotations

from datetime import datetime
import logging
from typing import TYPE_CHECKING

from homeassistant.const import STATE_HOME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import CONF_PERSON, Location, Source
from .logic.split import floor_minute
from .models import TripEntry

if TYPE_CHECKING:
    from .assistant import SuggestionAssistant
    from .coordinator import ArbeitszeitCoordinator

_LOGGER = logging.getLogger(__name__)

STATE_LEFT_HOME = "left_home_at"
STATE_TRIP_PENDING = "trip_pending"


class TripTracker:
    """Begins and ends business trips from sessions and the home zone."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: ArbeitszeitCoordinator,
        assistant: SuggestionAssistant,
    ) -> None:
        """Initialise."""
        self.hass = hass
        self.coordinator = coordinator
        self.assistant = assistant

    async def async_setup(self) -> None:
        """Register listeners and close a trip missed while not running."""
        entry = self.coordinator.config_entry
        entry.async_on_unload(self.coordinator.async_add_session_listener(self._on_session))
        entry.async_on_unload(
            async_track_time_change(self.hass, self._async_midnight, hour=0, minute=0, second=10)
        )
        await self.async_reconcile()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def _state(self) -> dict:
        return self.coordinator.storage.state

    def _person(self):
        person = self.coordinator.settings.get(CONF_PERSON)
        return self.hass.states.get(person) if person else None

    def person_home(self) -> bool:
        """Whether the configured person is at home."""
        state = self._person()
        return state is not None and state.state == STATE_HOME

    def left_home_at(self) -> datetime | None:
        """Last time the person left home (stored across restarts)."""
        raw = self._state.get(STATE_LEFT_HOME)
        return dt_util.parse_datetime(raw) if raw else None

    def departure(self, session_start: datetime) -> datetime:
        """Departure of a trip whose business trip session started at ``session_start``."""
        left = self.left_home_at()
        if left is None or left > session_start:
            return session_start
        if dt_util.as_local(left).date() != dt_util.as_local(session_start).date():
            return session_start
        departure = left
        day = dt_util.as_local(session_start).date()
        for session in self.coordinator.ledger.sessions(day):
            # the trip starts at the office after an office session
            if session.location == Location.OFFICE and departure <= session.end <= session_start:
                departure = session.end
        return departure

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    @callback
    def _on_session(self, event: str, location: Location, at: datetime, source: Source) -> None:
        if location != Location.BUSINESS_TRIP:
            return
        if event == "start":
            self.hass.async_create_task(self._async_business_trip_started(at, source))
        elif self._state.get(STATE_TRIP_PENDING):
            # ended before leaving home: no trip
            self._state.pop(STATE_TRIP_PENDING, None)
            self.hass.async_create_task(self.coordinator.storage.async_save_state())

    async def _async_business_trip_started(self, at: datetime, source: Source) -> None:
        if self.coordinator.open_trip is not None:
            return
        if self.person_home():
            self._state[STATE_TRIP_PENDING] = True
            await self.coordinator.storage.async_save_state()
            return
        await self.coordinator.async_trip_start(self.departure(at), source)

    async def async_home_leave(self, at: datetime) -> None:
        """The person left home."""
        self._state[STATE_LEFT_HOME] = floor_minute(at).isoformat()
        pending = self._state.pop(STATE_TRIP_PENDING, None)
        await self.coordinator.storage.async_save_state()
        current = self.coordinator.open_session
        if (
            pending
            and self.coordinator.open_trip is None
            and current is not None
            and current.location == Location.BUSINESS_TRIP
        ):
            await self.coordinator.async_trip_start(at, current.source)

    async def async_home_arrive(self, at: datetime) -> None:
        """The person came home: the trip in progress ends."""
        if self._state.pop(STATE_TRIP_PENDING, None):
            await self.coordinator.storage.async_save_state()
        if self.coordinator.open_trip is None:
            return
        entry = await self.coordinator.async_trip_end(at)
        if entry is not None:
            await self.async_feedback(entry)

    async def async_feedback(self, entry: TripEntry) -> None:
        """Notification with the evaluation of a recorded trip."""
        await self.assistant.async_trip_feedback(entry, self.coordinator.trip_result(entry))

    async def async_reconcile(self) -> None:
        """Close an open trip if the person is at home (missed arrival)."""
        trip = self.coordinator.open_trip
        state = self._person()
        if trip is None or state is None or state.state != STATE_HOME:
            return
        arrived = floor_minute(state.last_changed)
        if arrived <= trip.start:
            # at home since before the departure: the trip never left home
            _LOGGER.debug("Discarding trip %s, the person did not leave home", trip.id)
            await self.coordinator.async_discard_trip()
            return
        entry = await self.coordinator.async_trip_end(arrived)
        if entry is not None:
            await self.async_feedback(entry)

    async def _async_midnight(self, _now: datetime) -> None:
        await self.async_reconcile()
