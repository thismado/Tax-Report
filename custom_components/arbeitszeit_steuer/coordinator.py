"""Central manager: stamping, journal projection, day closing and live data."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import logging
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    ABSENCE_DAY_TYPES,
    CLOSING_HOUR,
    CLOSING_MINUTE,
    CONF_ODOMETER_SENSOR,
    DOMAIN,
    TODAY_OFF,
    DayType,
    Location,
    Source,
)
from .ledger import DaySummary, Ledger, YearCounts, target_for_day
from .logic.breaks import BreakRule, work_needed_for_target
from .logic.sites import (
    SiteDay,
    SitePeriod,
    expired_days,
    longest_stay,
    place_key,
    site_periods,
    town_key,
)
from .logic.split import combine_local, floor_minute, minutes_between, split_at_midnight
from .logic.tax import TaxInput, TaxResult, compute_tax
from .logic.travel import (
    TravelYear,
    TripResult,
    evaluate_trip,
    local_dates,
    normalize_meals,
    travel_year,
)
from .models import (
    BreakEntry,
    DayClosingEntry,
    DayFlagEntry,
    DayTypeEntry,
    DiscardedSessionEntry,
    JournalEntry,
    OdometerEntry,
    OpenSession,
    OpenTrip,
    SessionEntry,
    Suggestion,
    SuggestionStatus,
    TripEntry,
    VoidEntry,
)
from .settings import Settings, merged_options
from .storage import ArbeitszeitStorage
from .tax_params import TaxYearParameters
from .workday import PARTS, DayStatus, WorkdayChecker

_LOGGER = logging.getLogger(__name__)

type ArbeitszeitConfigEntry = ConfigEntry[ArbeitszeitCoordinator]

# Stamps may lie a little in the future (e.g. "+5 min" on a suggestion)
MAX_FUTURE: Final = timedelta(minutes=60)
# Catch-up of missed day closings is limited to this many days
MAX_CATCH_UP_DAYS: Final = 400
# Places of earlier trips offered in the correction card
MAX_KNOWN_PLACES: Final = 20
# Domains that are activated (turn_on) also at the end of a session
_ACTIVATE_ONLY_DOMAINS: Final = frozenset({"scene", "script"})


class _Unchanged:
    """Sentinel for "keep the current value"."""

    def __repr__(self) -> str:
        return "UNCHANGED"


UNCHANGED: Final = _Unchanged()


def _error(key: str, **placeholders: Any) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={k: str(v) for k, v in placeholders.items()},
    )


@dataclass(frozen=True, slots=True)
class TaxSnapshot:
    """Tax figures of one year."""

    year: int
    counts: YearCounts
    params: TaxYearParameters
    result: TaxResult
    travel: TravelYear


@dataclass(frozen=True, slots=True)
class ArbeitszeitData:
    """Snapshot for the entities."""

    now: datetime
    today: DaySummary
    status: DayStatus
    open_session: OpenSession | None
    week_minutes: int
    month_minutes: int
    year_minutes: int
    saldo_week: int
    saldo_month: int
    saldo_year: int
    target_minutes: int
    target_reached_at: datetime | None
    target_break_minutes: int | None
    open_suggestions: int
    forgotten: bool
    open_trip: OpenTrip | None
    sites: tuple[SitePeriod, ...]  # running three-month periods, next end first
    tax_current: TaxSnapshot
    tax_previous: TaxSnapshot


class ArbeitszeitCoordinator(DataUpdateCoordinator[ArbeitszeitData]):
    """Owns the journal and performs all changes."""

    config_entry: ArbeitszeitConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ArbeitszeitConfigEntry) -> None:
        """Initialise."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=1),
        )
        self.settings = Settings.from_options(entry.options)
        # what the running setup was built from (see option_changes)
        self._applied_options = merged_options(entry.options)
        self._applied_data = dict(entry.data)
        self.storage = ArbeitszeitStorage(hass)
        self.ledger = Ledger(dt_util.get_default_time_zone())
        self.workday = WorkdayChecker(hass, self)
        self._lock = asyncio.Lock()
        # Called after a session started/ended: (event, location, at, source)
        self._session_listeners: list[Callable[[str, Location, datetime, Source], None]] = []
        # Suggestions and notifications (set up after the coordinator)
        self.assistant: Any = None
        # Business trip capture (set up after the assistant)
        self.trips: Any = None
        # Places of the business trips (set up after the trips)
        self.places: Any = None
        # Repairs "Tag prüfen" (set up last)
        self.day_checks: Any = None

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    async def async_initialize(self) -> None:
        """Load the journal, catch up and schedule the daily jobs."""
        await self.storage.async_load()
        self.ledger.extend(self.storage.entries())
        if (trip := self.open_trip) is not None:
            self.ledger.set_open_trip(trip.id, trip.start)
        await self._async_rollover()
        await self._async_catch_up()
        await self._async_refresh_calendar()

        entry = self.config_entry
        entry.async_on_unload(
            async_track_time_change(self.hass, self._async_midnight, hour=0, minute=0, second=0)
        )
        entry.async_on_unload(
            async_track_time_change(
                self.hass,
                self._async_closing_time,
                hour=CLOSING_HOUR,
                minute=CLOSING_MINUTE,
                second=0,
            )
        )
        entry.async_on_unload(
            async_track_time_change(self.hass, self._async_calendar_tick, minute=(5, 35), second=0)
        )

    @callback
    def async_add_session_listener(
        self, listener: Callable[[str, Location, datetime, Source], None]
    ) -> Callable[[], None]:
        """Register a listener for session start/end ("start"/"stop")."""
        self._session_listeners.append(listener)

        def _remove() -> None:
            self._session_listeners.remove(listener)

        return _remove

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def tz(self):
        """Local time zone."""
        return dt_util.get_default_time_zone()

    @property
    def open_session(self) -> OpenSession | None:
        """The running session."""
        raw = self.storage.state.get("open_session")
        return OpenSession.from_dict(raw) if raw else None

    @property
    def open_trip(self) -> OpenTrip | None:
        """The business trip in progress."""
        raw = self.storage.state.get("open_trip")
        return OpenTrip.from_dict(raw) if raw else None

    def _now(self) -> datetime:
        return floor_minute(dt_util.now())

    def today(self) -> date:
        """Local date."""
        return dt_util.now().date()

    @property
    def write_lock(self) -> asyncio.Lock:
        """Lock for changes that read the journal before they write."""
        return self._lock

    def combine(self, day: date, value: time) -> datetime:
        """Local datetime from a date and a wall clock time."""
        return combine_local(day, value, self.tz)

    def suggestions(self) -> list[Suggestion]:
        """All stored suggestions."""
        return [Suggestion.from_dict(raw) for raw in self.storage.state.get("suggestions", [])]

    def open_suggestions(self) -> list[Suggestion]:
        """Suggestions waiting for an answer."""
        return [s for s in self.suggestions() if s.status == SuggestionStatus.OPEN]

    async def async_append(
        self, entries: Iterable[JournalEntry], *, reclose: bool = True
    ) -> set[date]:
        """Write entries to the journal and update the projection."""
        items = list(entries)
        if not items:
            return set()
        await self.storage.async_append(items)
        changed = self.ledger.extend(items)
        if reclose:
            await self._async_reclose(changed)
        return changed

    async def async_append_day_info(self, entries: Iterable[JournalEntry]) -> None:
        """Write calendar information; only days that are closed get a new closing.

        Days without a closing (e.g. before the installation) must not get one:
        they would count as missed workdays.
        """
        changed = await self.async_append(entries, reclose=False)
        await self._async_reclose({d for d in changed if self.ledger.closing(d) is not None})

    def _notify_session(self, event: str, location: Location, at: datetime, source: Source) -> None:
        for listener in list(self._session_listeners):
            try:
                listener(event, location, at, source)
            except Exception:
                _LOGGER.exception("Error in session listener")

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------
    @callback
    def option_changes(self) -> set[str] | None:
        """Option keys changed since the last call (``None``: the entry data changed).

        Options are compared with their defaults, so storing a default is no change.
        """
        entry = self.config_entry
        old_options, old_data = self._applied_options, self._applied_data
        self._applied_options = merged_options(entry.options)
        self._applied_data = dict(entry.data)
        if old_data != self._applied_data:
            return None
        return {
            key
            for key in old_options.keys() | self._applied_options.keys()
            if old_options.get(key) != self._applied_options.get(key)
        }

    @callback
    def async_reconfigure(self) -> None:
        """Apply changed settings that need no reload (see ``LIVE_KEYS``)."""
        self.settings = Settings.from_options(self.config_entry.options)
        if self.assistant is not None:
            self.assistant.async_reschedule()
        self.publish()

    @callback
    def target_preview(self, changes: Mapping[str, Any]) -> dict[str, Any]:
        """Today's target with changed (not yet saved) options."""
        settings = Settings.from_options({**self.config_entry.options, **changes})
        now = dt_util.now()
        today = now.date()
        day_settings = settings.day_settings
        open_session = self.open_session
        summary = self.ledger.summarize(today, day_settings, open_session, now)
        status = self.workday.status(today)
        target = target_for_day(summary.day_type, status.scheduled, day_settings.target_minutes)
        reached_at, break_minutes = self._target_reached(
            summary, target, open_session, now, settings.break_rule
        )
        return {
            "target_minutes": target,
            "reached_at": reached_at.isoformat() if reached_at else None,
            "break_minutes": break_minutes,
            "presence_minutes": work_needed_for_target(
                settings.target_minutes, 0, settings.break_rule
            ),
            "net_minutes": summary.net_minutes,
        }

    @callback
    def async_set_options(self, changes: Mapping[str, Any]) -> None:
        """Store changed options; the update listener applies them."""
        entry = self.config_entry
        self.hass.config_entries.async_update_entry(entry, options={**entry.options, **changes})

    @callback
    def publish(self) -> None:
        """Rebuild the snapshot and update the entities."""
        self.async_set_updated_data(self._build_data())

    def _validate_time(self, at: datetime) -> datetime:
        at = floor_minute(at)
        if at > dt_util.now() + MAX_FUTURE:
            raise _error("time_in_future", time=dt_util.as_local(at).strftime("%H:%M"))
        return at

    def _check_overlap(
        self, start: datetime, end: datetime | None, exclude: set[str] | None = None
    ) -> None:
        """Raise if ``start``..``end`` (``None`` = open end) overlaps a session."""
        exclude = exclude or set()
        first = dt_util.as_local(start).date() - timedelta(days=1)
        last = dt_util.as_local(end).date() if end else self.today()
        day = first
        while day <= last:
            for session in self.ledger.sessions(day):
                if session.id in exclude:
                    continue
                if session.end > start and (end is None or session.start < end):
                    raise _error(
                        "overlap",
                        start=dt_util.as_local(session.start).strftime("%d.%m. %H:%M"),
                        end=dt_util.as_local(session.end).strftime("%H:%M"),
                    )
            day += timedelta(days=1)

    def _session_entries(
        self,
        start: datetime,
        end: datetime,
        location: Location,
        source: Source,
        source_end: Source | None = None,
        supersedes: str | None = None,
        note: str | None = None,
    ) -> list[SessionEntry]:
        """Session entries for ``start``..``end``, split at local midnight."""
        entries: list[SessionEntry] = []
        for day, part_start, part_end in split_at_midnight(start, end, self.tz):
            if part_end <= part_start:
                continue
            entries.append(
                SessionEntry(
                    day=day,
                    start=part_start,
                    end=part_end,
                    location=location,
                    source=source if not entries else Source.SPLIT,
                    source_end=source_end,
                    supersedes=supersedes if not entries else None,
                    note=note,
                )
            )
        return entries

    async def _async_run_actions(self, location: Location, start: bool) -> None:
        """Switch the entities configured for ``location``."""
        entity_ids = (
            self.settings.start_actions(location) if start else self.settings.end_actions(location)
        )
        if not entity_ids:
            return
        if start:
            calls = {"turn_on": entity_ids}
        else:
            activate = [e for e in entity_ids if e.split(".")[0] in _ACTIVATE_ONLY_DOMAINS]
            calls = {
                "turn_on": activate,
                "turn_off": [e for e in entity_ids if e not in activate],
            }
        for service, ids in calls.items():
            if not ids:
                continue
            try:
                await self.hass.services.async_call(
                    "homeassistant", service, {"entity_id": ids}, blocking=False
                )
            except HomeAssistantError as err:
                _LOGGER.warning("Location action %s for %s failed: %s", service, ids, err)

    # ------------------------------------------------------------------
    # Stamping
    # ------------------------------------------------------------------
    async def async_start(
        self,
        location: Location,
        at: datetime | None = None,
        source: Source = Source.SERVICE,
        previous_end: datetime | None = None,
    ) -> OpenSession:
        """Start a session; a running one at another location is ended first.

        ``previous_end`` ends the running session earlier than ``at`` (e.g. at
        the last event at the old location); the gap counts as break.
        """
        async with self._lock:
            now = self._now()
            at = self._validate_time(at or now)
            current = self.open_session
            if current is not None:
                if current.location == location and previous_end is None:
                    return current
                end = floor_minute(previous_end) if previous_end else at
                end = max(end, current.start)
                if at < end:
                    raise _error("start_before_end", time=dt_util.as_local(end).strftime("%H:%M"))
                await self._async_close_open(current, end, source)
            self._check_overlap(at, None)
            session = OpenSession(start=at, location=location, source=source)
            self.storage.state["open_session"] = session.to_dict()
            await self.storage.async_save_state()
            if dt_util.as_local(at).date() < self.today():
                await self._async_rollover()
        await self._async_run_actions(location, start=True)
        self._notify_session("start", location, at, source)
        self.publish()
        return session

    async def async_stop(
        self, at: datetime | None = None, source: Source = Source.SERVICE
    ) -> list[SessionEntry]:
        """End the running session."""
        async with self._lock:
            current = self.open_session
            if current is None:
                raise _error("no_open_session")
            end = self._validate_time(at or self._now())
            if end < current.start:
                raise _error(
                    "end_before_start", start=dt_util.as_local(current.start).strftime("%H:%M")
                )
            entries = await self._async_close_open(current, end, source)
        self._notify_session("stop", current.location, end, source)
        self.publish()
        return entries

    async def _async_close_open(
        self, current: OpenSession, end: datetime, source: Source
    ) -> list[SessionEntry]:
        """Write the open session to the journal (lock must be held)."""
        note = None
        if current.source == Source.CORRECTION:
            note = "Beginn korrigiert"
        entries = self._session_entries(
            current.start, end, current.location, current.source, source, note=note
        )
        self.storage.state["open_session"] = None
        await self.storage.async_save_state()
        await self.async_append(entries)
        await self._async_run_actions(current.location, start=False)
        return entries

    async def async_discard_open(
        self, reason: str | None = None, source: Source = Source.CORRECTION
    ) -> DiscardedSessionEntry:
        """Discard the running session (wrong stamp); it counts as no working time.

        The end actions of the location run as on clock-out; the journal keeps a
        record of the discarded session.
        """
        async with self._lock:
            current = self.open_session
            if current is None:
                raise _error("no_open_session")
            end = max(self._now(), current.start)
            entry = DiscardedSessionEntry(
                day=dt_util.as_local(current.start).date(),
                start=current.start,
                end=end,
                location=current.location,
                session_id=current.id,
                session_source=current.source,
                source=source,
                note=reason,
            )
            self.storage.state["open_session"] = None
            await self.storage.async_save_state()
            await self.async_append([entry])
        await self._async_run_actions(current.location, start=False)
        self._notify_session("discard", current.location, end, source)
        self.publish()
        return entry

    async def async_adjust_open_start(
        self, start: datetime, source: Source = Source.CORRECTION
    ) -> None:
        """Move the start of the running session."""
        async with self._lock:
            current = self.open_session
            if current is None:
                raise _error("no_open_session")
            start = self._validate_time(start)
            self._check_overlap(start, None)
            current.start = start
            current.source = source
            self.storage.state["open_session"] = current.to_dict()
            await self.storage.async_save_state()
            if dt_util.as_local(start).date() < self.today():
                await self._async_rollover()
        self.publish()

    # ------------------------------------------------------------------
    # UI helpers (switches and selects)
    # ------------------------------------------------------------------
    @property
    def preferred_location(self) -> Location:
        """Location of the running session, else the last chosen one."""
        if (current := self.open_session) is not None:
            return current.location
        raw = self.storage.state.get("preferred_location")
        return Location(raw) if raw else Location.HOMEOFFICE

    async def async_select_location(self, location: Location, source: Source = Source.UI) -> None:
        """Choose the location; a running session changes the location."""
        self.storage.state["preferred_location"] = location.value
        await self.storage.async_save_state()
        current = self.open_session
        if current is not None and current.location != location:
            await self.async_start(location, source=source)
        else:
            self.publish()

    async def async_set_today(self, mode: str, source: Source = Source.UI) -> None:
        """One choice for today (select "Heute", ``TODAY_MODES``).

        A location starts or switches the session; a vacation/sick/free day
        set by the user is reset to automatic, because work is starting.
        ``off`` ends the running session (nothing to do without one).
        Vacation, sick or free ends the running session and sets the day type.
        """
        today = self.today()
        if mode in Location:
            location = Location(mode)
            self.storage.state["preferred_location"] = location.value
            await self.storage.async_save_state()
            if self.ledger.user_day_type(today) in ABSENCE_DAY_TYPES:
                await self.async_set_day_type(today, None, source=source)
            current = self.open_session
            if current is None or current.location != location:
                await self.async_start(location, source=source)
            else:
                self.publish()
            return
        day_type = None if mode == TODAY_OFF else DayType(mode)
        if self.open_session is not None:
            await self.async_stop(source=source)
        if day_type is not None:
            await self.async_set_day_type(today, day_type, source=source)

    async def async_apple_home(self, location: Location, turn_on: bool) -> None:
        """Stamp directly from an Apple Home switch and send feedback."""
        if turn_on:
            await self.async_start(location, source=Source.APPLE_HOME)
            event = "start"
        else:
            current = self.open_session
            if current is None or current.location != location:
                return
            await self.async_stop(source=Source.APPLE_HOME)
            event = "stop"
        if self.assistant is not None:
            await self.assistant.async_stamp_feedback(event, location)

    # ------------------------------------------------------------------
    # Day type, corrections and breaks
    # ------------------------------------------------------------------
    async def async_set_day_type(
        self,
        day: date,
        day_type: DayType | _Unchanged | None = UNCHANGED,
        company_car_used: bool | _Unchanged | None = UNCHANGED,
        source: Source = Source.SERVICE,
        note: str | None = None,
    ) -> None:
        """Set the day type (``None`` = automatic) and/or the company car flag."""
        entries: list[JournalEntry] = []
        if not isinstance(day_type, _Unchanged):
            entries.append(DayTypeEntry(day=day, day_type=day_type, source=source, note=note))
        if not isinstance(company_car_used, _Unchanged):
            entries.append(
                DayFlagEntry(day=day, company_car_used=company_car_used, source=source, note=note)
            )
        if not entries:
            raise _error("nothing_to_change")
        async with self._lock:
            await self.async_append(entries)
        self.publish()

    async def async_correct_session(
        self,
        day: date | None,
        start: time | None = None,
        end: time | None = None,
        location: Location | None = None,
        reason: str | None = None,
        session_id: str | None = None,
        delete: bool = False,
        source: Source = Source.CORRECTION,
    ) -> list[JournalEntry]:
        """Correct, add or delete a session; the original stays in the journal."""
        current = self.open_session
        if session_id and current is not None and session_id == current.id:
            if delete:
                await self.async_discard_open(reason, source)
                return []
            if start is None:
                raise _error("nothing_to_change")
            base_day = day or dt_util.as_local(current.start).date()
            await self.async_adjust_open_start(self.combine(base_day, start), source)
            return []

        async with self._lock:
            original: SessionEntry | None = None
            if session_id:
                entry = self.ledger.get(session_id)
                if not isinstance(entry, SessionEntry) or not self.ledger.is_effective(session_id):
                    raise _error("unknown_session", session_id=session_id)
                original = entry

            if delete:
                if original is None:
                    raise _error("session_id_required")
                void = VoidEntry(day=original.day, target=original.id, source=source, note=reason)
                await self.async_append([void])
                result: list[JournalEntry] = [void]
            else:
                base_day = day or (original.day if original else None)
                if base_day is None:
                    raise _error("date_required")
                if original is not None:
                    start_dt = (
                        self.combine(base_day, start)
                        if start
                        else self.combine(base_day, dt_util.as_local(original.start).time())
                    )
                    end_time = end or dt_util.as_local(original.end).time()
                    location = location or original.location
                else:
                    if start is None or end is None:
                        raise _error("start_end_required")
                    if location is None:
                        raise _error("location_required")
                    start_dt = self.combine(base_day, start)
                    end_time = end
                end_dt = self.combine(base_day, end_time)
                if end_dt <= start_dt:
                    end_dt = self.combine(base_day + timedelta(days=1), end_time)
                self._validate_time(end_dt)
                exclude = {original.id} if original else set()
                self._check_overlap(start_dt, end_dt, exclude)
                if current is not None and end_dt > current.start:
                    raise _error(
                        "overlap",
                        start=dt_util.as_local(current.start).strftime("%d.%m. %H:%M"),
                        end="…",
                    )
                result = list(
                    self._session_entries(
                        start_dt,
                        end_dt,
                        location,
                        source,
                        source,
                        supersedes=original.id if original else None,
                        note=reason,
                    )
                )
                if original is not None and not result:
                    result = [VoidEntry(day=original.day, target=original.id, source=source)]
                await self.async_append(result)
        self.publish()
        return result

    async def async_replace_day(
        self,
        day: date,
        ranges: list[tuple[time, time]],
        location: Location | None = None,
        source: Source = Source.CORRECTION,
        reason: str | None = None,
    ) -> list[JournalEntry]:
        """Replace all sessions of a day by ``ranges`` (evening correction)."""
        current = self.open_session
        if current is not None and dt_util.as_local(current.start).date() <= day:
            raise _error("session_open")
        async with self._lock:
            existing = self.ledger.sessions(day)
            if location is None:
                summary = self.ledger.summarize(day, self.settings.day_settings)
                location = _location_for_day_type(summary.day_type) or (
                    existing[0].location if existing else None
                )
            if location is None:
                raise _error("location_required")
            entries: list[JournalEntry] = [
                VoidEntry(day=day, target=s.id, source=source, note=reason) for s in existing
            ]
            for range_start, range_end in ranges:
                entries.extend(
                    self._session_entries(
                        self.combine(day, range_start),
                        self.combine(day, range_end),
                        location,
                        source,
                        source,
                        note=reason,
                    )
                )
            await self.async_append(entries)
        self.publish()
        return entries

    async def async_add_break(
        self,
        day: date,
        start: time | None = None,
        end: time | None = None,
        minutes: int | None = None,
        source: Source = Source.SERVICE,
        note: str | None = None,
    ) -> BreakEntry:
        """Add a manual break (time range or duration)."""
        if start is not None and end is not None:
            start_dt, end_dt = self.combine(day, start), self.combine(day, end)
            if end_dt <= start_dt:
                raise _error("end_before_start", start=start.strftime("%H:%M"))
            entry = BreakEntry(
                day=day,
                minutes=minutes_between(start_dt, end_dt),
                start=start_dt,
                end=end_dt,
                source=source,
                note=note,
            )
        elif minutes is not None and minutes > 0:
            entry = BreakEntry(day=day, minutes=int(minutes), source=source, note=note)
        else:
            raise _error("break_required")
        async with self._lock:
            await self.async_append([entry])
        self.publish()
        return entry

    async def async_delete_break(
        self, break_id: str, source: Source = Source.CORRECTION, note: str | None = None
    ) -> VoidEntry:
        """Remove a manual break; the original stays in the journal."""
        async with self._lock:
            entry = self.ledger.get(break_id)
            if not isinstance(entry, BreakEntry) or not self.ledger.is_effective(break_id):
                raise _error("unknown_break", break_id=break_id)
            void = VoidEntry(day=entry.day, target=entry.id, source=source, note=note)
            await self.async_append([void])
        self.publish()
        return void

    # ------------------------------------------------------------------
    # Business trips
    # ------------------------------------------------------------------
    async def async_trip_start(self, at: datetime, source: Source) -> OpenTrip:
        """Begin a business trip (departure); a trip in progress is kept."""
        async with self._lock:
            if (current := self.open_trip) is not None:
                return current
            trip = OpenTrip(start=floor_minute(at), source=source)
            self.storage.state["open_trip"] = trip.to_dict()
            await self.storage.async_save_state()
            await self._async_reclose(self.ledger.set_open_trip(trip.id, trip.start))
        self.publish()
        return trip

    async def async_trip_end(self, at: datetime) -> TripEntry | None:
        """End the trip in progress (return home); writes the journal entry."""
        async with self._lock:
            current = self.open_trip
            if current is None:
                return None
            entry = await self._async_close_trip(current, floor_minute(at), {})
        self.publish()
        return entry

    async def _async_close_trip(
        self, current: OpenTrip, end: datetime, fields: dict[str, Any]
    ) -> TripEntry | None:
        """Write the open trip to the journal (lock must be held)."""
        places, streets = self.open_trip_places(current, end)
        self.storage.state["open_trip"] = None
        await self.storage.async_save_state()
        changed = self.ledger.set_open_trip(None, None)
        start = fields.pop("start", None) or current.start
        if end <= start:
            # no time away: nothing to record
            await self._async_reclose(changed)
            return None
        edits = fields.pop("places", UNCHANGED)
        places, streets = self._edit_places(places, streets, edits, start, end)
        entry = TripEntry(
            day=dt_util.as_local(start).date(),
            start=start,
            end=end,
            source=current.source,
            places=places,
            streets=streets,
            **fields,
        )
        await self.async_append([entry])
        await self._async_reclose(changed)
        return entry

    async def async_discard_trip(self) -> None:
        """Drop the trip in progress (e.g. started by mistake)."""
        async with self._lock:
            if self.open_trip is None:
                raise _error("no_open_trip")
            self.storage.state["open_trip"] = None
            await self.storage.async_save_state()
            await self._async_reclose(self.ledger.set_open_trip(None, None))
        self.publish()

    def _check_trip_overlap(self, start: datetime, end: datetime, exclude: str | None) -> None:
        for trip in self.ledger.trips():
            if trip.id != exclude and trip.start < end and trip.end > start:
                raise _error(
                    "trip_overlap",
                    start=dt_util.as_local(trip.start).strftime("%d.%m. %H:%M"),
                    end=dt_util.as_local(trip.end).strftime("%d.%m. %H:%M"),
                )
        current = self.open_trip
        if current is not None and current.id != exclude and end > current.start:
            raise _error(
                "trip_overlap",
                start=dt_util.as_local(current.start).strftime("%d.%m. %H:%M"),
                end="…",
            )

    def _trip_meals(
        self, meals: Mapping[Any, str] | None, start: datetime, end: datetime
    ) -> dict[str, str] | None:
        """Validated meals per day (ISO date keys) or ``None`` (automatic)."""
        if meals is None:
            return None
        days = set(local_dates(start, end, self.tz))
        result: dict[str, str] = {}
        for key, value in meals.items():
            try:
                day = key if isinstance(key, date) else date.fromisoformat(str(key))
            except ValueError as err:
                raise _error("trip_meals_invalid", day=str(key)) from err
            if day not in days:
                raise _error("trip_meals_invalid", day=day.strftime("%d.%m.%Y"))
            if letters := normalize_meals(value):
                result[day.isoformat()] = letters
        return result

    def _edit_places(
        self,
        places: Mapping[str, str] | None,
        streets: Mapping[str, str] | None,
        edits: Mapping[Any, str] | str | _Unchanged | None,
        start: datetime,
        end: datetime,
    ) -> tuple[dict[str, str] | None, dict[str, str] | None]:
        """Places and streets per day of a trip after an edit.

        ``edits`` names the place of single days (others stay), one place for
        all days, or ``None`` to remove all. The street of a day goes when its
        town changes. Days outside the trip are dropped.
        """
        days = {d.isoformat() for d in local_dates(start, end, self.tz)}
        new_places = {k: v for k, v in (places or {}).items() if k in days}
        new_streets = {k: v for k, v in (streets or {}).items() if k in days}
        if not isinstance(edits, _Unchanged):
            for day, place in self._place_edits(edits, days).items():
                if town_key(place) != town_key(new_places.get(day, "")):
                    new_streets.pop(day, None)
                new_places[day] = place
        new_places = {k: new_places[k] for k in sorted(new_places) if new_places[k]}
        new_streets = {k: new_streets[k] for k in new_places if k in new_streets}
        return new_places or None, new_streets or None

    @staticmethod
    def _place_edits(edits: Mapping[Any, str] | str | None, days: set[str]) -> dict[str, str]:
        """Validated places by ISO date (empty: no place)."""
        if edits is None or isinstance(edits, str):
            edits = dict.fromkeys(days, edits or "")
        result: dict[str, str] = {}
        for key, value in edits.items():
            day = key.isoformat() if isinstance(key, date) else str(key)
            if day not in days:
                raise _error("trip_place_invalid", day=".".join(reversed(day.split("-"))))
            result[day] = " ".join(str(value or "").split())
        return result

    async def async_correct_trip(
        self,
        trip_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        *,
        overnight: bool | _Unchanged | None = UNCHANGED,
        meals: Mapping[Any, str] | _Unchanged | None = UNCHANGED,
        reimbursed: float | _Unchanged | None = UNCHANGED,
        places: Mapping[Any, str] | str | _Unchanged | None = UNCHANGED,
        unlimited: bool | _Unchanged = UNCHANGED,
        note: str | _Unchanged | None = UNCHANGED,
        delete: bool = False,
        source: Source = Source.CORRECTION,
    ) -> JournalEntry | OpenTrip | None:
        """Add, correct or delete a business trip; the original stays in the journal.

        For the trip in progress: ``delete`` discards it, an ``end`` ends it
        (with the other values), only a ``start`` moves its departure and
        ``places`` sets the places of the days so far.
        """
        current = self.open_trip
        if trip_id and current is not None and trip_id == current.id:
            if delete:
                await self.async_discard_trip()
                return None
            if end is None:
                if start is None and isinstance(places, _Unchanged):
                    raise _error("trip_end_required")
                return await self._async_change_open_trip(current, start, places)
            async with self._lock:
                start = self._validate_time(start or current.start)
                end = self._validate_time(end)
                if end <= start:
                    raise _error("trip_end_before_start")
                self._check_trip_overlap(start, end, current.id)
                fields: dict[str, Any] = {"start": start, "note": None}
                for key, value in (
                    ("overnight", overnight),
                    ("meals", meals),
                    ("reimbursed", reimbursed),
                    ("places", places),
                    ("unlimited", unlimited),
                    ("note", note),
                ):
                    if not isinstance(value, _Unchanged):
                        fields[key] = value
                if "meals" in fields:
                    fields["meals"] = self._trip_meals(fields["meals"], start, end)
                self._edit_places(None, None, places, start, end)  # validate before closing
                entry = await self._async_close_trip(current, end, fields)
            self.publish()
            return entry

        async with self._lock:
            original: TripEntry | None = None
            if trip_id:
                found = self.ledger.get(trip_id)
                if not isinstance(found, TripEntry) or not self.ledger.is_effective(trip_id):
                    raise _error("unknown_trip", trip_id=trip_id)
                original = found
            if delete:
                if original is None:
                    raise _error("trip_id_required")
                void = VoidEntry(day=original.day, target=original.id, source=source)
                await self.async_append([void])
                result: JournalEntry = void
            else:
                start = start or (original.start if original else None)
                end = end or (original.end if original else None)
                if start is None or end is None:
                    raise _error("trip_start_end_required")
                start, end = floor_minute(start), self._validate_time(end)
                if end <= start:
                    raise _error("trip_end_before_start")
                self._check_trip_overlap(start, end, original.id if original else None)

                def pick(value: Any, attr: str) -> Any:
                    if not isinstance(value, _Unchanged):
                        return value
                    return getattr(original, attr) if original else None

                new_places, new_streets = self._edit_places(
                    original.places if original else None,
                    original.streets if original else None,
                    places,
                    start,
                    end,
                )
                entry = TripEntry(
                    day=dt_util.as_local(start).date(),
                    start=start,
                    end=end,
                    overnight=pick(overnight, "overnight"),
                    meals=None,
                    reimbursed=pick(reimbursed, "reimbursed"),
                    places=new_places,
                    streets=new_streets,
                    unlimited=bool(pick(unlimited, "unlimited")),
                    supersedes=original.id if original else None,
                    note=pick(note, "note"),
                    source=source,
                )
                new_meals = pick(meals, "meals")
                if isinstance(meals, _Unchanged) and new_meals is not None:
                    # kept meals: drop days outside the changed dates
                    days = {d.isoformat() for d in local_dates(start, end, self.tz)}
                    new_meals = {k: v for k, v in new_meals.items() if k in days}
                entry.meals = self._trip_meals(new_meals, start, end)
                await self.async_append([entry])
                result = entry
        self.publish()
        return result

    async def _async_change_open_trip(
        self,
        current: OpenTrip,
        start: datetime | None,
        places: Mapping[Any, str] | str | _Unchanged | None,
    ) -> OpenTrip:
        async with self._lock:
            current = self.open_trip or current
            now = self._now()
            if start is not None:
                start = self._validate_time(start)
                self._check_trip_overlap(start, now, current.id)
                current.start = start
            start = current.start
            if not isinstance(places, _Unchanged):
                days = {d.isoformat() for d in local_dates(start, max(start, now), self.tz)}
                current.places = {**current.places, **self._place_edits(places, days)}
            self.storage.state["open_trip"] = current.to_dict()
            await self.storage.async_save_state()
            await self._async_reclose(self.ledger.set_open_trip(current.id, start))
        self.publish()
        return current

    # ------------------------------------------------------------------
    # Places of the trips and the three-month limit
    # ------------------------------------------------------------------
    def open_trip_places(
        self, trip: OpenTrip, end: datetime | None = None
    ) -> tuple[dict[str, str], dict[str, str]]:
        """Places and streets per day of the trip in progress.

        The place entered by the user, else where the company car stood
        longest during the working time (business trip sessions) of the day.
        """
        end = max(trip.start, end or self._now())
        stops = [(datetime.fromisoformat(at), address) for at, address in trip.stops]
        # where the trip began is no place of work, even if it is reported again
        departure = {address for at, address in stops if at <= trip.start}
        stays = [
            (at, "" if address in departure else address)
            for at, address in stops
            if at > trip.start
        ]
        current = self.open_session
        places: dict[str, str] = {}
        streets: dict[str, str] = {}
        for day in local_dates(trip.start, end, self.tz):
            limit = min(end, self.combine(day + timedelta(days=1), time.min))
            spans = [
                (max(s.start, trip.start), min(s.end, limit))
                for s in self.ledger.sessions(day)
                if s.location == Location.BUSINESS_TRIP
            ]
            if current is not None and current.location == Location.BUSINESS_TRIP:
                first = max(current.start, trip.start, self.combine(day, time.min))
                spans.append((first, limit))
            found = longest_stay(stays, spans)
            key = day.isoformat()
            place = trip.places.get(key, found.town if found else None)
            if place is None:
                continue
            places[key] = place
            if found and found.street and town_key(found.town) == town_key(place):
                streets[key] = found.street
        return places, streets

    def _worked(self, day: date) -> bool:
        """Whether a trip day with a place was a working day there."""
        return (
            bool(self.ledger.sessions(day))
            or (day == self.today() and self.open_session is not None)
            or self.workday.status(day).is_workday
        )

    def _site_days(
        self, places: Mapping[str, str] | None, streets: Mapping[str, str] | None
    ) -> dict[date, SiteDay]:
        """Days of a trip with a known place."""
        result: dict[date, SiteDay] = {}
        for key, place in (places or {}).items():
            if place:
                day = date.fromisoformat(key)
                street = (streets or {}).get(key)
                result[day] = SiteDay(day, place, street, self._worked(day))
        return result

    def site_periods(self) -> list[SitePeriod]:
        """Three-month periods of all places, from the trips as they are now."""
        days: list[SiteDay] = []
        for trip in self.ledger.trips():
            if not trip.unlimited:
                days += self._site_days(trip.places, trip.streets).values()
        if (current := self.open_trip) is not None:
            days += self._site_days(*self.open_trip_places(current)).values()
        return site_periods(days)

    def known_places(self) -> list[str]:
        """Places of the trips so far, the latest first (suggestions in the cards)."""
        places: dict[str, str] = {}
        for trip in reversed(self.ledger.trips()):
            for _day, place in sorted((trip.places or {}).items(), reverse=True):
                places.setdefault(place_key(place), place)
        return list(places.values())[:MAX_KNOWN_PLACES]

    def running_periods(self, periods: Iterable[SitePeriod]) -> tuple[SitePeriod, ...]:
        """Begun periods without an interruption of four weeks until today."""
        today = self.today()
        running = [p for p in periods if p.end is not None and today < p.restart]
        return tuple(sorted(running, key=lambda p: (p.end, p.key)))

    def trip_result(
        self, trip: TripEntry, periods: Iterable[SitePeriod] | None = None
    ) -> TripResult:
        """Meal allowances of a trip with the current options.

        ``periods`` (see ``site_periods``) saves computing them for every trip.
        """
        settings = self.settings
        expired: frozenset[date] = frozenset()
        if trip.places and not trip.unlimited:
            expired = expired_days(
                local_dates(trip.start, trip.end, self.tz),
                self._site_days(trip.places, trip.streets),
                self.site_periods() if periods is None else periods,
            )
        meals = (
            None
            if trip.meals is None
            else {date.fromisoformat(k): v for k, v in trip.meals.items()}
        )
        return evaluate_trip(
            trip.start,
            trip.end,
            self.tz,
            settings.tax_parameters,
            overnight=trip.overnight,
            meals=meals,
            breakfast_default=settings.trip_breakfast_default,
            reimbursed=trip.reimbursed,
            reimbursement=settings.trip_reimbursement,
            expired=expired,
        )

    def travel_snapshot(
        self,
        year: int,
        until: date | None = None,
        periods: Iterable[SitePeriod] | None = None,
    ) -> TravelYear:
        """Business trips of ``year`` (days up to ``until``)."""
        if periods is None:
            periods = self.site_periods()
        results = [
            self.trip_result(trip, periods)
            for trip in self.ledger.trips()
            if dt_util.as_local(trip.start).year <= year <= dt_util.as_local(trip.end).year
        ]
        return travel_year(year, results, until)

    # ------------------------------------------------------------------
    # Import and odometer
    # ------------------------------------------------------------------
    async def async_import_entries(self, entries: list[JournalEntry]) -> None:
        """Write imported entries; past days get calendar info and closings."""
        async with self._lock:
            await self.async_append_import(entries)
        self.publish()

    async def async_append_import(self, entries: list[JournalEntry]) -> None:
        """Write imported entries while holding the write lock."""
        today = self.today()
        days = sorted({e.day for e in entries if e.day < today})
        if days:
            try:
                await self.workday.async_record(days[0], days[-1], sensor_days=days, keep=PARTS)
            except HomeAssistantError as err:
                _LOGGER.warning("Calendar lookup for the import failed: %s", err)
        await self.async_append(entries)

    async def async_revert_import(
        self, entries: list[JournalEntry], unclosed: Iterable[date]
    ) -> None:
        """Write the entries that undo an import while holding the write lock.

        ``unclosed`` are the days that had no closing record before the import
        (usually before the installation). If nothing is left on such a day,
        its closing is removed again: it would count as a missed workday.
        """
        changed = await self.async_append(entries, reclose=False)
        empty: set[date] = set()
        voids: list[JournalEntry] = []
        for day in unclosed:
            if (
                self.ledger.sessions(day)
                or self.ledger.breaks(day)
                or self.ledger.user_day_type(day) is not None
                or self.ledger.trip_for_day(day) is not None
            ):
                continue
            empty.add(day)
            voids.extend(
                VoidEntry(day=day, target=e.id, source=Source.IMPORT)
                for e in self.ledger.entries_for_day(day)
                if isinstance(e, DayClosingEntry) and self.ledger.is_effective(e.id)
            )
        await self.async_append(voids, reclose=False)
        await self._async_reclose(changed - empty)

    async def async_record_odometer(self, day: date | None = None) -> None:
        """Store the current odometer reading of the company car."""
        entity_id = self.settings.get(CONF_ODOMETER_SENSOR)
        if not entity_id or (state := self.hass.states.get(entity_id)) is None:
            return
        try:
            value = float(state.state)
        except ValueError:
            return
        day = day or self.today()
        readings = self.ledger.odometer_readings(day)
        if readings and readings[-1].value_km == value:
            return
        await self.async_append(
            [OdometerEntry(day=day, at=dt_util.now(), value_km=value, source=Source.SYSTEM)],
            reclose=False,
        )

    # ------------------------------------------------------------------
    # Midnight, closing and catch-up
    # ------------------------------------------------------------------
    async def _async_rollover(self) -> None:
        """Write the parts of the open session before today to the journal."""
        current = self.open_session
        if current is None:
            return
        today_start = combine_local(self.today(), time.min, self.tz)
        if current.start >= today_start:
            return
        entries = self._session_entries(
            current.start, today_start, current.location, current.source, Source.SPLIT
        )
        current.start = today_start
        current.source = Source.SPLIT
        self.storage.state["open_session"] = current.to_dict()
        await self.storage.async_save_state()
        await self.async_append(entries)

    async def _async_midnight(self, _now: datetime) -> None:
        async with self._lock:
            await self._async_rollover()
            await self.async_record_odometer()
        await self._async_refresh_calendar()
        self.publish()

    async def _async_closing_time(self, _now: datetime) -> None:
        today = self.today()
        async with self._lock:
            await self.async_record_odometer(today)
            await self.workday.async_record_sensor()
            await self.async_close_day(today)
            self.storage.state["last_closed_day"] = today.isoformat()
            await self.storage.async_save_state()
        self.publish()

    async def _async_calendar_tick(self, _now: datetime) -> None:
        await self._async_refresh_calendar()
        self.publish()

    async def _async_refresh_calendar(self) -> None:
        """Today's holiday and absence; once a day also holidays missed before."""
        today = self.today()
        try:
            readable = await self.workday.async_record(today, today)
            await self.workday.async_review(readable)
        except HomeAssistantError as err:
            _LOGGER.warning("Calendar refresh failed: %s", err)

    def _last_closed_day(self) -> date | None:
        raw = self.storage.state.get("last_closed_day")
        return date.fromisoformat(raw) if raw else None

    async def _async_catch_up(self) -> None:
        """Close days missed while Home Assistant was not running."""
        yesterday = self.today() - timedelta(days=1)
        last = self._last_closed_day()
        if last is None:
            # First start: there is nothing to close before the installation.
            self.storage.state["last_closed_day"] = yesterday.isoformat()
            await self.storage.async_save_state()
            return
        if last >= yesterday:
            return
        first = max(last + timedelta(days=1), yesterday - timedelta(days=MAX_CATCH_UP_DAYS))
        await self.async_close_days(first, yesterday)
        self.storage.state["last_closed_day"] = yesterday.isoformat()
        await self.storage.async_save_state()

    async def async_close_days(self, first: date, last: date) -> None:
        """Record calendar information and close every day in ``first``..``last``."""
        try:
            await self.workday.async_record(first, last)
        except HomeAssistantError as err:
            _LOGGER.warning("Calendar lookup for %s..%s failed: %s", first, last, err)
        day = first
        while day <= last:
            await self.async_close_day(day)
            day += timedelta(days=1)

    async def _async_reclose(self, days: Iterable[date]) -> None:
        """Re-close past days whose evaluation changed."""
        today = self.today()
        last = self._last_closed_day()
        closings = [
            closing
            for day in sorted(days)
            if day < today
            and (self.ledger.closing(day) is not None or (last is not None and day <= last))
            and (closing := self._changed_closing(day)) is not None
        ]
        await self.async_append(closings, reclose=False)

    def _changed_closing(self, day: date) -> DayClosingEntry | None:
        """New closing record of a day; ``None`` if nothing changed."""
        closing = self.build_closing(day)
        previous = self.ledger.closing(day)
        if previous is not None and _closing_values(previous) == _closing_values(closing):
            return None
        return closing

    def build_closing(self, day: date) -> DayClosingEntry:
        """Closing record of a day from the current journal (not written)."""
        settings = self.settings.day_settings
        now = dt_util.now()
        summary = self.ledger.summarize(day, settings, self.open_session, now)
        status = self.workday.status(day)
        previous = self.ledger.closing(day)
        of_day = [s for s in self.suggestions() if s.day == day]
        unconfirmed = sum(
            1 for s in of_day if s.status in (SuggestionStatus.OPEN, SuggestionStatus.EXPIRED)
        )
        if not of_day and previous is not None:
            # suggestions are pruned after a month; keep the recorded count
            unconfirmed = previous.unconfirmed_suggestions
        return DayClosingEntry(
            day=day,
            revision=(previous.revision + 1) if previous else 1,
            day_type=summary.day_type,
            overridden_day_type=summary.overridden_day_type,
            scheduled_workday=status.scheduled,
            holiday=status.holiday,
            gross_minutes=summary.work.gross_minutes,
            gap_minutes=summary.work.gap_minutes,
            manual_break_minutes=summary.work.manual_break_minutes,
            deduction_minutes=summary.work.deduction_minutes,
            net_minutes=summary.net_minutes,
            target_minutes=target_for_day(
                summary.day_type, status.scheduled, settings.target_minutes
            ),
            session_count=len(summary.sessions),
            company_car_used=summary.company_car_used,
            company_car_reason=summary.company_car_reason,
            odometer_start=summary.odometer_start,
            odometer_end=summary.odometer_end,
            car_arrival=summary.car_arrival,
            car_departure=summary.car_departure,
            unconfirmed_suggestions=unconfirmed,
        )

    async def async_close_day(self, day: date) -> DayClosingEntry | None:
        """Write a closing record if the day changed since the last one."""
        closing = self._changed_closing(day)
        if closing is not None:
            await self.async_append([closing], reclose=False)
        return closing

    # ------------------------------------------------------------------
    # Live data
    # ------------------------------------------------------------------
    async def _async_update_data(self) -> ArbeitszeitData:
        return self._build_data()

    def _net_between(
        self, start: date, end: date, open_session: OpenSession | None, now: datetime
    ) -> int:
        settings = self.settings.day_settings
        days = {d for d in self.ledger.days() if start <= d <= end}
        today = now.date()
        if start <= today <= end:
            days.add(today)
        return sum(self.ledger.summarize(d, settings, open_session, now).net_minutes for d in days)

    def tax_snapshot(
        self,
        year: int,
        open_session: OpenSession | None,
        now: datetime,
        periods: Iterable[SitePeriod] | None = None,
    ) -> TaxSnapshot:
        today = now.date()
        settings = self.settings
        counts = self.ledger.year_counts(
            year,
            settings.day_settings,
            lambda day: self.workday.status(day).scheduled,
            until=today,
            open_session=open_session,
            now=now,
        )
        params = settings.tax_parameters(year)
        months = today.month if year == today.year else (12 if year < today.year else 0)
        result = compute_tax(
            TaxInput(
                home_office_days=counts.home_office_days,
                office_days=counts.office_days,
                company_car_trips=counts.company_car_trips,
                distance_km=settings.distance_km,
                list_price=settings.list_price,
                ev_factor=settings.ev_factor,
                car_months=params.car_months,
                months_elapsed=months,
            ),
            params,
        )
        return TaxSnapshot(
            year=year,
            counts=counts,
            params=params,
            result=result,
            travel=self.travel_snapshot(year, today, periods),
        )

    def _target_reached(
        self,
        summary: DaySummary,
        target: int,
        open_session: OpenSession | None,
        now: datetime,
        rule: BreakRule | None = None,
    ) -> tuple[datetime | None, int | None]:
        """When the daily target is (or was) reached and the break included."""
        if target <= 0:
            return None, None
        rule = rule or self.settings.break_rule
        work = summary.work
        needed = work_needed_for_target(target, work.recorded_break_minutes, rule)
        if needed is None:
            return None, None
        break_included = needed - target + work.recorded_break_minutes
        # session time needed (manual breaks are taken within sessions)
        remaining = needed + work.manual_break_minutes
        for span in summary.sessions:
            length = minutes_between(span.start, span.end)
            if remaining <= length:
                return span.start + timedelta(minutes=remaining), break_included
            remaining -= length
        if open_session is not None:
            return floor_minute(now) + timedelta(minutes=remaining), break_included
        return None, break_included

    def _build_data(self) -> ArbeitszeitData:
        now = dt_util.now()
        today = now.date()
        settings = self.settings
        day_settings = settings.day_settings
        open_session = self.open_session
        summary = self.ledger.summarize(today, day_settings, open_session, now)
        status = self.workday.status(today)
        target = target_for_day(summary.day_type, status.scheduled, day_settings.target_minutes)
        reached_at, break_included = self._target_reached(summary, target, open_session, now)

        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        year_start = today.replace(month=1, day=1)
        yesterday = today - timedelta(days=1)

        forgotten = False
        if open_session is not None:
            running = minutes_between(open_session.start, now)
            forgotten = running >= settings.forgotten_minutes or (
                now.time() >= settings.reminder_time
            )

        periods = self.site_periods()

        return ArbeitszeitData(
            now=now,
            today=summary,
            status=status,
            open_session=open_session,
            week_minutes=self._net_between(week_start, today, open_session, now),
            month_minutes=self._net_between(month_start, today, open_session, now),
            year_minutes=self._net_between(year_start, today, open_session, now),
            saldo_week=self.ledger.closed_saldo(week_start, yesterday),
            saldo_month=self.ledger.closed_saldo(month_start, yesterday),
            saldo_year=self.ledger.closed_saldo(year_start, yesterday),
            target_minutes=target,
            target_reached_at=reached_at,
            target_break_minutes=break_included,
            open_suggestions=len(self.open_suggestions()),
            forgotten=forgotten,
            open_trip=self.open_trip,
            sites=self.running_periods(periods),
            tax_current=self.tax_snapshot(today.year, open_session, now, periods),
            tax_previous=self.tax_snapshot(today.year - 1, open_session, now, periods),
        )


def _location_for_day_type(day_type: DayType) -> Location | None:
    return {
        DayType.HOMEOFFICE: Location.HOMEOFFICE,
        DayType.OFFICE: Location.OFFICE,
        DayType.BUSINESS_TRIP: Location.BUSINESS_TRIP,
    }.get(day_type)


_CLOSING_IGNORED = frozenset({"id", "created", "revision", "source", "note"})


def _closing_values(closing: DayClosingEntry) -> dict[str, Any]:
    return {k: v for k, v in closing.to_dict().items() if k not in _CLOSING_IGNORED}
