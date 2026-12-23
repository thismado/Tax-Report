"""Places of the business trips and the warning before the three months end.

While a trip is running, the address of the parked company car is recorded
with every change. Which address counts for a day (the longest stay during the
working time) is only decided when the places are read, so corrected sessions
count, too. Without an address sensor the user enters the places.

The address keeps the last parking position while driving. A car tracker
reports "unknown" then, so with a tracker the time on the road is left out;
at home and at the office the car is at no place of a trip.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.const import STATE_HOME, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change

from .const import CONF_CAR_ADDRESS_SENSOR, CONF_CAR_TRACKER, CONF_OFFICE_ZONE
from .detectors import in_zone
from .logic.sites import SitePeriod

if TYPE_CHECKING:
    from .assistant import SuggestionAssistant
    from .coordinator import ArbeitszeitCoordinator

STATE_SITE_WARNINGS = "site_warnings"
WARNING_DAYS = 14
WARNING_HOUR = 9
# warnings already sent are forgotten this long after the end of the period
_KEEP_DAYS = 365


class TripPlaces:
    """Records where the company car stands and warns before the limit."""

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
        """Record with every update (at least once a minute), check once a day."""
        entry = self.coordinator.config_entry
        entry.async_on_unload(self.coordinator.async_add_listener(self.async_record))
        entry.async_on_unload(
            async_track_time_change(
                self.hass, self._async_daily, hour=WARNING_HOUR, minute=0, second=0
            )
        )
        self.async_record()

    # ------------------------------------------------------------------
    # Address of the company car
    # ------------------------------------------------------------------
    def _current(self) -> tuple[str, datetime] | None:
        """Address (empty: driving, home or office) and since when; None: no data."""
        settings = self.coordinator.settings
        state = self.hass.states.get(settings.get(CONF_CAR_ADDRESS_SENSOR))
        if state is None or state.state == STATE_UNAVAILABLE:
            return None
        address = "" if state.state == STATE_UNKNOWN else state.state
        since = state.last_changed
        tracker = settings.get(CONF_CAR_TRACKER)
        if tracker and (car := self.hass.states.get(tracker)) is not None:
            if car.state == STATE_UNAVAILABLE:
                return None
            if car.state in (STATE_UNKNOWN, STATE_HOME) or in_zone(
                self.hass, car, settings.get(CONF_OFFICE_ZONE)
            ):
                address = ""
            since = max(since, car.last_changed)
        return address, since

    @callback
    def async_record(self) -> None:
        """Add the current address to the running trip if it changed."""
        trip = self.coordinator.open_trip
        entity_id = self.coordinator.settings.get(CONF_CAR_ADDRESS_SENSOR)
        if trip is None or not entity_id:
            return
        state = self.hass.states.get(entity_id)
        if (
            not trip.stops
            and state is not None
            and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            and state.last_changed <= trip.start
        ):
            # where the car stood at the departure, whatever the tracker says
            found = (state.state, state.last_changed)
        else:
            found = self._current()
        if found is None:
            return
        address, since = found
        if trip.stops:
            last_at, last_address = trip.stops[-1]
            if address == last_address:
                return
            since = max(since, datetime.fromisoformat(last_at))
        trip.stops.append([since.isoformat(), address])
        self.coordinator.storage.state["open_trip"] = trip.to_dict()
        self.hass.async_create_task(self.coordinator.storage.async_save_state())

    # ------------------------------------------------------------------
    # Warning
    # ------------------------------------------------------------------
    async def _async_daily(self, _now: datetime) -> None:
        await self.async_check()

    async def async_check(self) -> None:
        """Warn once per period about two weeks before the three months end."""
        coordinator = self.coordinator
        today = coordinator.today()
        warned: dict[str, str] = coordinator.storage.state.setdefault(STATE_SITE_WARNINGS, {})
        oldest = (today - timedelta(days=_KEEP_DAYS)).isoformat()
        outdated = [key for key, end in warned.items() if end < oldest]
        for key in outdated:
            del warned[key]
        changed = bool(outdated)
        for period in coordinator.running_periods(coordinator.site_periods()):
            key = f"{period.key}|{period.start}"
            if key in warned or not self._due(period):
                continue
            if await self.assistant.async_site_warning(period):
                warned[key] = str(period.end)
                changed = True
        if changed:
            await coordinator.storage.async_save_state()

    def _due(self, period: SitePeriod) -> bool:
        today = self.coordinator.today()
        return period.end is not None and (
            today <= period.end <= today + timedelta(days=WARNING_DAYS)
        )
