"""Working day detection: weekdays, holidays and absences.

"Heute Arbeitstag" = configured weekday AND no holiday AND no absence
(vacation, sick, free) AND, if configured, the workday entity is on.

A holiday comes from the holiday calendar, from the days off every year
(option), from the workday sensor or from the user (day type "holiday").

The results are written to the journal as ``DayTypeEntry`` with source
``calendar`` (a separate track that never overrides a manual choice), so
past days keep the information even if the calendar changes later. Holidays
that were missed (calendar chosen later or not readable on that day) are
looked up again for closed days, see ``async_review``.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    ABSENCE_DAY_TYPES,
    CONF_ABSENCE_CALENDARS,
    CONF_ANNUAL_DAYS_OFF,
    CONF_HOLIDAY_CALENDAR,
    CONF_KEYWORDS_FREE,
    CONF_KEYWORDS_SICK,
    CONF_KEYWORDS_VACATION,
    CONF_WORKDAY_ENTITY,
    DayType,
    Source,
)
from .logic.days_off import day_off_names
from .logic.split import local_midnight
from .models import DayClosingEntry, DayTypeEntry

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitCoordinator

_LOGGER = logging.getLogger(__name__)

# Reasons (translated in the binary sensor attributes)
REASON_WORKDAY = "workday"
REASON_WEEKEND = "not_a_workday"
REASON_HOLIDAY = "holiday"
REASON_WORKDAY_ENTITY = "workday_entity"

# What is recorded for a day; each part has its own source and is looked up on
# its own, so one unreadable calendar does not hide the others.
PART_HOLIDAY: Final = "holiday"
PART_DAY_OFF: Final = "day_off"
PART_SENSOR: Final = "no_workday"
PART_ABSENCE: Final = "day_type"
PARTS: Final = (PART_HOLIDAY, PART_DAY_OFF, PART_SENSOR, PART_ABSENCE)
# The parts that make a day a holiday, with the option they depend on
HOLIDAY_SOURCES: Final = {
    PART_HOLIDAY: CONF_HOLIDAY_CALENDAR,
    PART_DAY_OFF: CONF_ANNUAL_DAYS_OFF,
    PART_SENSOR: CONF_WORKDAY_ENTITY,
}

# Closed days looked up again: regularly, and after one of the options changed
REVIEW_DAYS: Final = 35
REVIEW_DAYS_CHANGED: Final = 366

WORKDAY_DOMAIN: Final = "workday"
WORKDAY_CHECK_DATE: Final = "check_date"

# Absence types by priority when several calendar entries match
_ABSENCE_ORDER = (DayType.SICK, DayType.VACATION, DayType.FREE)


@dataclass(frozen=True, slots=True)
class DayStatus:
    """Working day status of a calendar day."""

    day: date
    weekday: bool  # configured weekday
    holiday: str | None  # name of the holiday
    absence: DayType | None  # vacation/sick/free (manual or calendar)
    workday_entity: bool | None  # state of the optional workday entity
    set_as_holiday: bool = False  # the user chose the day type "holiday"

    @property
    def is_holiday(self) -> bool:
        """Holiday by name (calendar, option) or set by the user."""
        return self.holiday is not None or self.set_as_holiday

    @property
    def scheduled(self) -> bool:
        """Configured weekday without holiday (the daily target applies)."""
        return self.weekday and not self.is_holiday and self.workday_entity is not False

    @property
    def is_workday(self) -> bool:
        """Scheduled and no absence: suggestions are sent."""
        return self.scheduled and self.absence is None

    @property
    def reason(self) -> str:
        """Why the day is (not) a working day."""
        if not self.weekday:
            return REASON_WEEKEND
        if self.is_holiday:
            return REASON_HOLIDAY
        if self.workday_entity is False:
            return REASON_WORKDAY_ENTITY
        if self.absence is not None:
            return self.absence.value
        return REASON_WORKDAY


def has_holiday_source(options: Mapping[str, Any]) -> bool:
    """Whether public holidays can be recognized at all."""
    return bool(options.get(CONF_HOLIDAY_CALENDAR) or options.get(CONF_WORKDAY_ENTITY))


def _keywords(value: Any) -> list[re.Pattern[str]]:
    """Comma separated keywords; each matches at the start of a word.

    ``Urlaub`` matches "Urlaubstag" but not "Sonderurlaub" (add it as its own
    keyword if needed). Matching ignores case.
    """
    return [
        re.compile(r"\b" + re.escape(k.strip()), re.IGNORECASE)
        for k in str(value or "").split(",")
        if k.strip()
    ]


def _event_days(event: dict[str, Any], start: date, end: date) -> list[date]:
    """Calendar days in ``start``..``end`` covered by an event."""
    raw_start, raw_end = event.get("start"), event.get("end")
    try:
        if isinstance(raw_start, str) and len(raw_start) == 10:
            first = date.fromisoformat(raw_start)
            # all-day events: end is exclusive
            last = date.fromisoformat(raw_end) - timedelta(days=1) if raw_end else first
        else:
            ev_start = dt_util.as_local(_as_datetime(raw_start))
            ev_end = dt_util.as_local(_as_datetime(raw_end or raw_start))
            first = ev_start.date()
            # an event ending exactly at midnight does not cover the next day
            last = (ev_end - timedelta(microseconds=1)).date() if ev_end > ev_start else first
    except (TypeError, ValueError):
        return []
    first, last = max(first, start), min(last, end)
    days: list[date] = []
    while first <= last:
        days.append(first)
        first += timedelta(days=1)
    return days


def _days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def _as_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    parsed = dt_util.parse_datetime(str(value))
    if parsed is None:
        raise ValueError(value)
    return parsed


class WorkdayChecker:
    """Determines working days and records calendar information."""

    def __init__(self, hass: HomeAssistant, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        self._hass = hass
        self._coordinator = coordinator
        # parts of the closed days reviewed today (see async_review)
        self._reviewed_on: date | None = None
        self._reviewed: set[str] = set()

    @property
    def _options(self) -> dict[str, Any]:
        return self._coordinator.settings.options

    def _sensor_state(self) -> bool | None:
        """State of the workday sensor (``None``: not configured or not known)."""
        entity_id = self._options.get(CONF_WORKDAY_ENTITY)
        state = self._hass.states.get(entity_id) if entity_id else None
        if state is None or state.state not in (STATE_ON, STATE_OFF):
            return None
        return state.state == STATE_ON

    def status(self, day: date) -> DayStatus:
        """Working day status from the journal and options."""
        ledger = self._coordinator.ledger
        manual = ledger.manual_day_type(day)
        workday_entity = self._sensor_state() if day == dt_util.now().date() else None
        if workday_entity is None and ledger.no_workday(day):
            workday_entity = False
        return DayStatus(
            day=day,
            weekday=self._weekday(day),
            holiday=ledger.holiday(day),
            absence=manual if manual in ABSENCE_DAY_TYPES else None,
            workday_entity=workday_entity,
            set_as_holiday=ledger.user_day_type(day) == DayType.HOLIDAY,
        )

    def _weekday(self, day: date) -> bool:
        return day.weekday() in self._coordinator.settings.workdays

    # ------------------------------------------------------------------
    # Sources (``None``: not configured or not readable, so nothing is known)
    # ------------------------------------------------------------------
    async def _async_events(
        self, entity_ids: list[str], start: date, end: date
    ) -> list[dict[str, Any]] | None:
        """Events of calendars in ``start``..``end`` (``None``: none or not readable)."""
        if not entity_ids:
            return None
        tz = dt_util.get_default_time_zone()
        try:
            response = await self._hass.services.async_call(
                "calendar",
                "get_events",
                {
                    "entity_id": entity_ids,
                    "start_date_time": local_midnight(start, tz),
                    "end_date_time": local_midnight(end + timedelta(days=1), tz),
                },
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.warning("Could not read calendars %s: %s", entity_ids, err)
            return None
        answers = response or {}
        if any(entity_id not in answers for entity_id in entity_ids):
            # one of several calendars is not loaded (yet)
            _LOGGER.warning("Could not read all calendars of %s", entity_ids)
            return None
        return [event for data in answers.values() for event in (data or {}).get("events", [])]

    async def async_holidays(self, start: date, end: date) -> dict[date, str] | None:
        """Names of the public holidays from the holiday calendar."""
        calendar = self._options.get(CONF_HOLIDAY_CALENDAR)
        events = await self._async_events([calendar] if calendar else [], start, end)
        if events is None:
            return None
        holidays: dict[date, str] = {}
        for event in events:
            for day in _event_days(event, start, end):
                holidays.setdefault(day, str(event.get("summary") or "Feiertag"))
        return holidays

    async def async_absences(self, start: date, end: date) -> dict[date, DayType] | None:
        """Vacation, sick and free days from the absence calendars."""
        calendars = list(self._options.get(CONF_ABSENCE_CALENDARS) or [])
        events = await self._async_events(calendars, start, end)
        if events is None:
            return None
        keywords = {
            DayType.VACATION: _keywords(self._options.get(CONF_KEYWORDS_VACATION)),
            DayType.SICK: _keywords(self._options.get(CONF_KEYWORDS_SICK)),
            DayType.FREE: _keywords(self._options.get(CONF_KEYWORDS_FREE)),
        }
        found: dict[date, set[DayType]] = {}
        for event in events:
            summary = str(event.get("summary") or "")
            matched = {
                dt for dt, words in keywords.items() if any(w.search(summary) for w in words)
            }
            if not matched:
                continue
            for day in _event_days(event, start, end):
                found.setdefault(day, set()).update(matched)
        return {
            day: next(dt for dt in _ABSENCE_ORDER if dt in types) for day, types in found.items()
        }

    def days_off(self, start: date, end: date) -> dict[date, str]:
        """Names of the days off every year (option)."""
        names = day_off_names(
            self._options.get(CONF_ANNUAL_DAYS_OFF) or [], self._hass.config.language
        )
        return {
            day: names[day.month, day.day]
            for day in _days_between(start, end)
            if (day.month, day.day) in names
        }

    async def async_sensor_days(self, days: Collection[date]) -> dict[date, bool] | None:
        """Configured weekdays on which the workday sensor is off (``True``) or on.

        Past days can only be asked for sensors of the integration "Workday";
        days without an answer are missing.
        """
        entity_id = self._options.get(CONF_WORKDAY_ENTITY)
        if not entity_id:
            return None
        today = dt_util.now().date()
        result: dict[date, bool] = {}
        past: list[date] = []
        for day in sorted(days):
            if not self._weekday(day):
                result[day] = False
            elif day == today:
                if (state := self._sensor_state()) is None:
                    return None
                result[day] = not state
            elif day < today:
                past.append(day)
        entry = er.async_get(self._hass).async_get(entity_id)
        if not past or entry is None or entry.platform != WORKDAY_DOMAIN:
            return result
        if not self._hass.services.has_service(WORKDAY_DOMAIN, WORKDAY_CHECK_DATE):
            return None
        for day in past:
            try:
                response = await self._hass.services.async_call(
                    WORKDAY_DOMAIN,
                    WORKDAY_CHECK_DATE,
                    {"entity_id": entity_id, "check_date": day},
                    blocking=True,
                    return_response=True,
                )
            except (HomeAssistantError, ValueError) as err:
                _LOGGER.warning("Could not ask %s for %s: %s", entity_id, day, err)
                return None
            answer: Any = (response or {}).get(entity_id)
            if not isinstance(answer, Mapping) or "workday" not in answer:
                return None
            result[day] = not answer["workday"]
        return result

    async def _async_lookup(
        self, start: date, end: date, parts: Collection[str], sensor_days: Collection[date]
    ) -> dict[str, Mapping[date, Any]]:
        """Values by day for each part that is configured and could be read."""
        found: dict[str, Mapping[date, Any] | None] = {}
        if PART_HOLIDAY in parts:
            found[PART_HOLIDAY] = await self.async_holidays(start, end)
        if PART_DAY_OFF in parts:
            found[PART_DAY_OFF] = self.days_off(start, end)
        if PART_SENSOR in parts:
            found[PART_SENSOR] = await self.async_sensor_days(sensor_days)
        if PART_ABSENCE in parts:
            found[PART_ABSENCE] = await self.async_absences(start, end)
        return {part: values for part, values in found.items() if values is not None}

    # ------------------------------------------------------------------
    # Journal
    # ------------------------------------------------------------------
    async def _async_write(
        self,
        days: Collection[date],
        found: Mapping[str, Mapping[date, Any]],
        keep: Collection[str] = (),
    ) -> None:
        """Write the days whose information changed.

        Parts that are not in ``found`` stay as they are. Values already
        recorded for the parts in ``keep`` are neither changed nor removed.
        """
        ledger = self._coordinator.ledger
        entries: list[DayTypeEntry] = []
        for day in sorted(days):
            current = ledger.calendar_entry(day)
            old = {part: (getattr(current, part) or None) if current else None for part in PARTS}
            new = dict(old)
            for part, values in found.items():
                if (part in keep and old[part]) or (part == PART_SENSOR and day not in values):
                    continue
                new[part] = values.get(day) or None
            if new != old:
                values = {**new, PART_SENSOR: bool(new[PART_SENSOR])}
                entries.append(DayTypeEntry(day=day, source=Source.CALENDAR, **values))
        await self._coordinator.async_append_day_info(entries)

    async def async_record(
        self,
        start: date,
        end: date,
        *,
        sensor_days: Collection[date] | None = None,
        keep: Collection[str] = (),
    ) -> set[str]:
        """Write changed information about ``start``..``end`` to the journal.

        ``sensor_days`` are the days asked from the workday sensor (default:
        all). Returns the parts that could be read.
        """
        days = _days_between(start, end)
        found = await self._async_lookup(
            start, end, PARTS, days if sensor_days is None else sensor_days
        )
        await self._async_write(days, found, keep)
        return set(found)

    async def async_record_sensor(self) -> None:
        """Keep today's state of the workday sensor (before the day is closed)."""
        today = dt_util.now().date()
        found = await self._async_lookup(today, today, (PART_SENSOR,), (today,))
        await self._async_write((today,), found)

    async def async_review(self, readable: Collection[str]) -> None:
        """Look up the holidays of closed days again and correct their balance.

        Once a day for the last weeks: a holiday is missed if the calendar
        could not be read on that day or Home Assistant was not running. For a
        whole year after one of the options changed (also after the update to
        the first version with this review). Recorded holidays are only
        removed if the option they came from was changed.

        ``readable`` are the parts whose source is ready now. The others are
        reviewed as soon as they are.
        """
        coordinator = self._coordinator
        today = dt_util.now().date()
        if self._reviewed_on != today:
            self._reviewed_on, self._reviewed = today, set()
        current = {part: self._options.get(key) or None for part, key in HOLIDAY_SOURCES.items()}
        # Without a source nothing can be read; recorded days stay as they are
        unset = {part for part in current if part != PART_DAY_OFF and current[part] is None}
        parts = (current.keys() & {*readable, *unset}) - self._reviewed
        if not parts:
            return

        state = coordinator.storage.state
        checked: dict[str, Any] | None = state.get("holiday_sources")
        changed = {p for p in parts if p not in (checked or {}) or checked[p] != current[p]}
        replaced = {part for part in changed if part in (checked or {})}
        days = REVIEW_DAYS_CHANGED if changed else REVIEW_DAYS
        closings = coordinator.ledger.closed_days(
            today - timedelta(days=days), today - timedelta(days=1)
        )
        closed = {closing.day for closing in closings}
        if checked is None and self._options.get(CONF_WORKDAY_ENTITY):
            async with coordinator.write_lock:
                await self._async_record_sensor_closings(closings)
        if closed:
            # The workday sensor is asked day by day: only for days with a target
            # and only for the last weeks, unless another sensor was chosen.
            recent = today - timedelta(days=REVIEW_DAYS)
            ask = {
                closing.day
                for closing in closings
                if PART_SENSOR in replaced
                or (closing.scheduled_workday and (PART_SENSOR in changed or closing.day >= recent))
            }
            # not under the lock: a calendar may take a while to answer
            found = await self._async_lookup(min(closed), max(closed), parts, ask)
            async with coordinator.write_lock:
                await self._async_write(closed, found, HOLIDAY_SOURCES.keys() - replaced)
            parts &= {*found, *unset}
        self._reviewed |= parts
        if done := changed & parts:
            state["holiday_sources"] = {**(checked or {}), **{part: current[part] for part in done}}
            await coordinator.storage.async_save_state()

    async def _async_record_sensor_closings(self, closings: list[DayClosingEntry]) -> None:
        """Take over days off reported by the workday sensor before they were recorded.

        Up to version 0.8 only the closing record shows them: no target on a
        configured weekday without a holiday. A later correction would bring
        the target back.
        """
        ledger = self._coordinator.ledger
        entries: list[DayTypeEntry] = []
        for closing in closings:
            if (
                closing.scheduled_workday
                or closing.holiday
                or not self._weekday(closing.day)
                or ledger.is_holiday(closing.day)
            ):
                continue
            absence = entry.day_type if (entry := ledger.calendar_entry(closing.day)) else None
            entries.append(
                DayTypeEntry(
                    day=closing.day, day_type=absence, no_workday=True, source=Source.CALENDAR
                )
            )
        await self._coordinator.async_append_day_info(entries)
