"""Working day detection: weekdays, public holiday calendar and absences.

"Heute Arbeitstag" = configured weekday AND no public holiday AND no absence
(vacation, sick, free) AND, if configured, the workday entity is on.

Calendar results are written to the journal as ``DayTypeEntry`` with source
``calendar`` (a separate track that never overrides a manual choice), so
past days keep the information even if the calendar changes later.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import (
    ABSENCE_DAY_TYPES,
    CONF_ABSENCE_CALENDARS,
    CONF_HOLIDAY_CALENDAR,
    CONF_KEYWORDS_FREE,
    CONF_KEYWORDS_SICK,
    CONF_KEYWORDS_VACATION,
    CONF_WORKDAY_ENTITY,
    DayType,
    Source,
)
from .logic.split import local_midnight
from .models import DayTypeEntry

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitCoordinator

_LOGGER = logging.getLogger(__name__)

# Reasons (translated in the binary sensor attributes)
REASON_WORKDAY = "workday"
REASON_WEEKEND = "not_a_workday"
REASON_HOLIDAY = "holiday"
REASON_WORKDAY_ENTITY = "workday_entity"

# Absence types by priority when several calendar entries match
_ABSENCE_ORDER = (DayType.SICK, DayType.VACATION, DayType.FREE)


@dataclass(frozen=True, slots=True)
class DayStatus:
    """Working day status of a calendar day."""

    day: date
    weekday: bool  # configured weekday
    holiday: str | None
    absence: DayType | None  # vacation/sick/free (manual or calendar)
    workday_entity: bool | None  # state of the optional workday entity (today only)

    @property
    def scheduled(self) -> bool:
        """Configured weekday without public holiday (the daily target applies)."""
        return self.weekday and self.holiday is None and self.workday_entity is not False

    @property
    def is_workday(self) -> bool:
        """Scheduled and no absence: suggestions are sent."""
        return self.scheduled and self.absence is None

    @property
    def reason(self) -> str:
        """Why the day is (not) a working day."""
        if not self.weekday:
            return REASON_WEEKEND
        if self.holiday is not None:
            return REASON_HOLIDAY
        if self.workday_entity is False:
            return REASON_WORKDAY_ENTITY
        if self.absence is not None:
            return self.absence.value
        return REASON_WORKDAY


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

    @property
    def _options(self) -> dict[str, Any]:
        return self._coordinator.settings.options

    def status(self, day: date) -> DayStatus:
        """Working day status from the journal and options."""
        settings = self._coordinator.settings
        ledger = self._coordinator.ledger
        manual = ledger.manual_day_type(day)
        absence = manual if manual in ABSENCE_DAY_TYPES else None
        workday_entity: bool | None = None
        entity_id = self._options.get(CONF_WORKDAY_ENTITY)
        if entity_id and day == dt_util.now().date():
            state = self._hass.states.get(entity_id)
            if state is not None and state.state in (STATE_ON, "off"):
                workday_entity = state.state == STATE_ON
        return DayStatus(
            day=day,
            weekday=day.weekday() in settings.workdays,
            holiday=ledger.holiday(day),
            absence=absence,
            workday_entity=workday_entity,
        )

    async def _async_events(
        self, entity_ids: list[str], start: date, end: date
    ) -> list[dict[str, Any]] | None:
        """Events of calendars in ``start``..``end`` (``None`` on error)."""
        if not entity_ids:
            return []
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
        events: list[dict[str, Any]] = []
        for data in (response or {}).values():
            events.extend((data or {}).get("events", []))
        return events

    async def async_calendar_info(
        self, start: date, end: date
    ) -> dict[date, tuple[str | None, DayType | None]] | None:
        """Holiday name and absence type per day from the calendars.

        Returns ``None`` if a calendar could not be read (nothing is changed then).
        """
        holiday_cal = self._options.get(CONF_HOLIDAY_CALENDAR)
        absence_cals = list(self._options.get(CONF_ABSENCE_CALENDARS) or [])
        if not holiday_cal and not absence_cals:
            return {}

        holidays: dict[date, str] = {}
        if holiday_cal:
            events = await self._async_events([holiday_cal], start, end)
            if events is None:
                return None
            for event in events:
                for day in _event_days(event, start, end):
                    holidays.setdefault(day, str(event.get("summary") or "Feiertag"))

        absences: dict[date, set[DayType]] = {}
        if absence_cals:
            events = await self._async_events(absence_cals, start, end)
            if events is None:
                return None
            keywords = {
                DayType.VACATION: _keywords(self._options.get(CONF_KEYWORDS_VACATION)),
                DayType.SICK: _keywords(self._options.get(CONF_KEYWORDS_SICK)),
                DayType.FREE: _keywords(self._options.get(CONF_KEYWORDS_FREE)),
            }
            for event in events:
                summary = str(event.get("summary") or "")
                matched = {
                    dt for dt, words in keywords.items() if any(w.search(summary) for w in words)
                }
                if not matched:
                    continue
                for day in _event_days(event, start, end):
                    absences.setdefault(day, set()).update(matched)

        result: dict[date, tuple[str | None, DayType | None]] = {}
        day = start
        while day <= end:
            found = absences.get(day, set())
            absence = next((dt for dt in _ABSENCE_ORDER if dt in found), None)
            result[day] = (holidays.get(day), absence)
            day += timedelta(days=1)
        return result

    async def async_record(self, start: date, end: date) -> set[date]:
        """Write changed calendar information of ``start``..``end`` to the journal."""
        info = await self.async_calendar_info(start, end)
        if not info:
            return set()
        ledger = self._coordinator.ledger
        entries: list[DayTypeEntry] = []
        for day, (holiday, absence) in info.items():
            current = ledger.calendar_entry(day)
            if current is None and holiday is None and absence is None:
                continue
            if current is not None and (current.holiday, current.day_type) == (holiday, absence):
                continue
            entries.append(
                DayTypeEntry(day=day, day_type=absence, holiday=holiday, source=Source.CALENDAR)
            )
        if entries:
            await self._coordinator.async_append(entries)
        return {e.day for e in entries}
