"""Detectors that propose stamps.

* Home office: the laptop is online on the home network while the person is
  at home (debounced); offline asks "Pause oder Feierabend?".
* Office: entering and leaving the office zone.
* Business trip: a calendar entry with the keyword (or the distance rule)
  when leaving home stamps directly; the return home asks for the end.
* Company car: arrival and departure at the office are recorded.

Every entity comes from the options; a detector without its entity is off.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_HOME, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util
from homeassistant.util.location import distance

from .const import (
    CONF_CAR_TRACKER,
    CONF_LAPTOP_ENTITY,
    CONF_LAPTOP_OFFLINE_MINUTES,
    CONF_LAPTOP_ONLINE_MINUTES,
    CONF_OFFICE_ZONE,
    CONF_OFFICE_ZONE_DETECTION,
    CONF_PERSON,
    CONF_TRIP_CALENDAR,
    CONF_TRIP_DISTANCE_KM,
    CONF_TRIP_DISTANCE_RULE,
    CONF_TRIP_KEYWORD,
    CONF_TRIP_POSITION_SOURCE,
    POSITION_SOURCE_CAR,
    Location,
    Source,
)
from .logic.split import floor_minute, local_midnight
from .models import CarEvent, CarEventEntry, SuggestionKind

if TYPE_CHECKING:
    from .assistant import SuggestionAssistant
    from .coordinator import ArbeitszeitCoordinator
    from .trips import TripTracker

_LOGGER = logging.getLogger(__name__)
_IGNORED_STATES = (STATE_UNAVAILABLE, STATE_UNKNOWN)


def _changed_at(state: State) -> datetime:
    return floor_minute(state.last_changed)


def in_zone(hass: HomeAssistant, state: State | None, zone_entity: str | None) -> bool:
    """Whether a person or tracker state is in the zone (by name or position)."""
    if state is None or not zone_entity or state.state in _IGNORED_STATES:
        return False
    zone = hass.states.get(zone_entity)
    if zone is None:
        return False
    names = {zone.name.lower(), zone_entity.split(".", 1)[1].lower()}
    if state.state.lower() in names:
        return True
    lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
    zlat, zlon = zone.attributes.get("latitude"), zone.attributes.get("longitude")
    radius = zone.attributes.get("radius")
    if None in (lat, lon, zlat, zlon, radius):
        return False
    meters = distance(float(lat), float(lon), float(zlat), float(zlon))
    return meters is not None and meters <= float(radius)


class Detectors:
    """All detectors of one config entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: ArbeitszeitCoordinator,
        assistant: SuggestionAssistant,
        trips: TripTracker | None = None,
    ) -> None:
        """Initialise."""
        self.hass = hass
        self.coordinator = coordinator
        self.assistant = assistant
        self.trips = trips
        self._laptop_timer: CALLBACK_TYPE | None = None
        self._left_home_at: datetime | None = None

    def _opt(self, key: str) -> Any:
        return self.coordinator.settings.get(key)

    async def async_setup(self) -> None:
        """Listen to the configured entities."""
        entry = self.coordinator.config_entry
        if laptop := self._opt(CONF_LAPTOP_ENTITY):
            entry.async_on_unload(
                async_track_state_change_event(self.hass, [laptop], self._laptop_changed)
            )
            entry.async_on_unload(self._cancel_laptop_timer)
        if person := self._opt(CONF_PERSON):
            entry.async_on_unload(
                async_track_state_change_event(self.hass, [person], self._person_changed)
            )
        if car := self._opt(CONF_CAR_TRACKER):
            entry.async_on_unload(
                async_track_state_change_event(self.hass, [car], self._car_changed)
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _in_zone(self, state: State | None, zone_entity: str | None) -> bool:
        return in_zone(self.hass, state, zone_entity)

    def _today(self) -> date:
        return dt_util.now().date()

    def _previous_end(self, location: Location, fallback: datetime) -> tuple[datetime, str | None]:
        """End of the running session at ``location``: its last event, else ``fallback``."""
        current = self.coordinator.open_session
        last = self.assistant.last_event(location)
        if current is not None and last is not None and current.start <= last[0] <= fallback:
            return last
        return fallback, None

    # ------------------------------------------------------------------
    # Laptop (home office)
    # ------------------------------------------------------------------
    def _cancel_laptop_timer(self) -> None:
        if self._laptop_timer is not None:
            self._laptop_timer()
            self._laptop_timer = None

    @staticmethod
    def laptop_online(state: State | None) -> bool | None:
        """Online state of the laptop entity (``None`` = unknown)."""
        if state is None or state.state in _IGNORED_STATES:
            return None
        if state.domain == "device_tracker":
            return state.state == STATE_HOME
        return state.state == STATE_ON

    async def _laptop_changed(self, event: Event[EventStateChangedData]) -> None:
        new = event.data["new_state"]
        old = event.data["old_state"]
        online = self.laptop_online(new)
        if online is None or online == self.laptop_online(old):
            return
        assert new is not None
        self._cancel_laptop_timer()
        since = _changed_at(new)
        minutes = int(
            self._opt(CONF_LAPTOP_ONLINE_MINUTES if online else CONF_LAPTOP_OFFLINE_MINUTES) or 0
        )

        async def _confirmed(_now: datetime) -> None:
            self._laptop_timer = None
            entity = self._opt(CONF_LAPTOP_ENTITY)
            if self.laptop_online(self.hass.states.get(entity)) != online:
                return
            if online:
                await self._async_laptop_online(since)
            else:
                await self._async_laptop_offline(since)

        self._laptop_timer = async_call_later(self.hass, minutes * 60, _confirmed)

    async def _async_laptop_online(self, since: datetime) -> None:
        if not self.assistant.person_home():
            return
        current = self.coordinator.open_session
        if current is not None and current.location == Location.HOMEOFFICE:
            return
        previous_end, previous_event = (None, None)
        if current is not None:
            previous_end, previous_event = self._previous_end(current.location, since)
        await self.assistant.async_suggest(
            SuggestionKind.START,
            Source.LAPTOP,
            since,
            Location.HOMEOFFICE,
            event="laptop_online",
            previous_end=previous_end,
            previous_event=previous_event,
        )

    async def _async_laptop_offline(self, since: datetime) -> None:
        await self.assistant.async_record_event(Location.HOMEOFFICE, "laptop_offline", since)
        current = self.coordinator.open_session
        if current is None or current.location != Location.HOMEOFFICE:
            return
        await self.assistant.async_suggest(
            SuggestionKind.STOP,
            Source.LAPTOP,
            since,
            Location.HOMEOFFICE,
            event="laptop_offline",
        )

    # ------------------------------------------------------------------
    # Person: office zone, home zone, business trip
    # ------------------------------------------------------------------
    async def _person_changed(self, event: Event[EventStateChangedData]) -> None:
        new, old = event.data["new_state"], event.data["old_state"]
        if new is None or new.state in _IGNORED_STATES:
            return
        at = _changed_at(new)
        was_home = old is not None and old.state == STATE_HOME
        is_home = new.state == STATE_HOME

        if self._opt(CONF_OFFICE_ZONE_DETECTION):
            zone = self._opt(CONF_OFFICE_ZONE)
            was_in, is_in = self._in_zone(old, zone), self._in_zone(new, zone)
            if is_in and not was_in:
                await self._async_office_enter(at)
            elif was_in and not is_in:
                await self._async_office_leave(at)

        if is_home and not was_home and old is not None:
            await self._async_home_arrive(at)
        elif was_home and not is_home:
            await self._async_home_leave(at)
        elif not is_home and self._opt(CONF_TRIP_POSITION_SOURCE) != POSITION_SOURCE_CAR:
            await self._async_check_distance(new)

    async def _async_office_enter(self, at: datetime) -> None:
        current = self.coordinator.open_session
        if current is not None and current.location == Location.OFFICE:
            return
        previous_end, previous_event = (None, None)
        if current is not None:
            previous_end, previous_event = self._previous_end(current.location, at)
        await self.assistant.async_suggest(
            SuggestionKind.START,
            Source.ZONE,
            at,
            Location.OFFICE,
            event="zone_enter",
            previous_end=previous_end,
            previous_event=previous_event,
        )

    async def _async_office_leave(self, at: datetime) -> None:
        await self.assistant.async_record_event(Location.OFFICE, "zone_leave", at)
        current = self.coordinator.open_session
        if current is None or current.location != Location.OFFICE:
            return
        await self.assistant.async_suggest(
            SuggestionKind.STOP, Source.ZONE, at, Location.OFFICE, event="zone_leave"
        )

    async def _async_home_arrive(self, at: datetime) -> None:
        self._left_home_at = None
        if self.trips is not None:
            # the trip ends at the front door; its info comes before the question
            await self.trips.async_home_arrive(at)
        current = self.coordinator.open_session
        if current is not None and current.location == Location.BUSINESS_TRIP:
            await self.assistant.async_record_event(Location.BUSINESS_TRIP, "home_arrive", at)
            await self.assistant.async_suggest(
                SuggestionKind.STOP,
                Source.BUSINESS_TRIP,
                at,
                Location.BUSINESS_TRIP,
                event="home_arrive",
            )
        await self.assistant.async_person_home()

    async def _async_home_leave(self, at: datetime) -> None:
        self._left_home_at = at
        if self.trips is not None:
            await self.trips.async_home_leave(at)
        current = self.coordinator.open_session
        if current is not None and current.location == Location.BUSINESS_TRIP:
            return
        if not self.coordinator.workday.status(self._today()).is_workday:
            return
        if (summary := await self._async_trip_calendar_entry()) is not None:
            await self._async_start_trip(at, f"Kalender: „{summary}“")

    async def _async_trip_calendar_entry(self) -> str | None:
        """Summary of today's calendar entry with the trip keyword."""
        calendar = self._opt(CONF_TRIP_CALENDAR)
        keyword = str(self._opt(CONF_TRIP_KEYWORD) or "").strip().lower()
        if not calendar or not keyword:
            return None
        tz = dt_util.get_default_time_zone()
        today = self._today()
        try:
            response = await self.hass.services.async_call(
                "calendar",
                "get_events",
                {
                    "entity_id": calendar,
                    "start_date_time": local_midnight(today, tz),
                    "end_date_time": local_midnight(today + timedelta(days=1), tz),
                },
                blocking=True,
                return_response=True,
            )
        except HomeAssistantError as err:
            _LOGGER.warning("Could not read the business trip calendar: %s", err)
            return None
        for data in (response or {}).values():
            for event in (data or {}).get("events", []):
                summary = str(event.get("summary") or "")
                if keyword in summary.lower():
                    return summary
        return None

    async def _async_check_distance(self, state: State) -> None:
        """Distance rule: far enough from home after leaving it today."""
        if not self._opt(CONF_TRIP_DISTANCE_RULE) or self._left_home_at is None:
            return
        if dt_util.as_local(self._left_home_at).date() != self._today():
            return
        current = self.coordinator.open_session
        if current is not None and current.location == Location.BUSINESS_TRIP:
            return
        lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
        if lat is None or lon is None:
            return
        meters = distance(
            float(lat), float(lon), self.hass.config.latitude, self.hass.config.longitude
        )
        limit = float(self._opt(CONF_TRIP_DISTANCE_KM) or 0) * 1000
        if meters is None or limit <= 0 or meters < limit:
            return
        if not self.coordinator.workday.status(self._today()).is_workday:
            return
        await self._async_start_trip(
            self._left_home_at, f"Mehr als {int(limit / 1000)} km von zu Hause entfernt"
        )

    async def _async_start_trip(self, at: datetime, detail: str) -> None:
        current = self.coordinator.open_session
        previous_end = None
        if current is not None:
            previous_end, _event = self._previous_end(current.location, at)
        try:
            await self.coordinator.async_start(
                Location.BUSINESS_TRIP, at, Source.BUSINESS_TRIP, previous_end=previous_end
            )
        except HomeAssistantError as err:
            _LOGGER.warning("Business trip could not be stamped: %s", err)
            return
        time_text = dt_util.as_local(at).strftime("%H:%M")
        await self.assistant.async_info(
            f"Dienstreise ab {time_text} gestempelt",
            f"Home-Zone um {time_text} verlassen. {detail}. Anpassen im Dashboard.",
            tag="arbz_trip",
        )

    # ------------------------------------------------------------------
    # Company car
    # ------------------------------------------------------------------
    async def _car_changed(self, event: Event[EventStateChangedData]) -> None:
        new, old = event.data["new_state"], event.data["old_state"]
        if new is None or new.state in _IGNORED_STATES:
            return
        zone = self._opt(CONF_OFFICE_ZONE)
        was_in, is_in = self._in_zone(old, zone), self._in_zone(new, zone)
        at = _changed_at(new)
        day = dt_util.as_local(at).date()
        if is_in != was_in and (old is not None and old.state not in _IGNORED_STATES):
            car_event = CarEvent.ARRIVE if is_in else CarEvent.LEAVE
            await self.coordinator.async_append(
                [CarEventEntry(day=day, event=car_event, at=at, source=Source.ZONE)]
            )
            await self.coordinator.async_record_odometer(day)
            self.coordinator.publish()
        if (
            not is_in
            and new.state != STATE_HOME
            and self._opt(CONF_TRIP_POSITION_SOURCE) == POSITION_SOURCE_CAR
        ):
            await self._async_check_distance(new)
