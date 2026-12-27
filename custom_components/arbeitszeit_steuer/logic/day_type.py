"""Day type resolution (office > business trip > home office > days without work)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ..const import (
    ABSENCE_DAY_TYPES,
    DAY_TYPE_PRIORITY,
    LOCATION_TO_DAY_TYPE,
    WORK_DAY_TYPES,
    DayType,
    Location,
)


@dataclass(frozen=True, slots=True)
class DayTypeResult:
    """Resolved type of a day."""

    day_type: DayType
    # A manually set vacation/sick/free day that was overridden by work sessions
    overridden: DayType | None = None


def resolve_day_type(
    session_locations: Iterable[Location],
    manual: DayType | None,
    on_trip: bool = False,
    holiday: bool = False,
) -> DayTypeResult:
    """Resolve the day type from the locations of the day's sessions.

    * Any work session makes the day a work day; the location with the
      highest priority wins (an office session makes it an office day).
    * A manually set work type takes part in the priority comparison.
    * A manually set vacation/sick/free day is overridden by work sessions;
      the result reports this so the UI can show a hint. (A manually set
      holiday is no longer the type of the day either, but the day keeps no
      target, so there is nothing to report.)
    * Without sessions the manual type applies; a day of a business trip
      (``on_trip``) is a business trip day, a ``holiday`` is a holiday,
      otherwise the day is free.
    """
    locations = list(session_locations)
    candidates = {LOCATION_TO_DAY_TYPE[loc] for loc in locations}
    if manual in WORK_DAY_TYPES:
        candidates.add(manual)

    if candidates:
        best = max(candidates, key=lambda dt: DAY_TYPE_PRIORITY[dt])
        overridden = manual if (manual in ABSENCE_DAY_TYPES and locations) else None
        return DayTypeResult(best, overridden)

    if manual is None and on_trip:
        return DayTypeResult(DayType.BUSINESS_TRIP)
    return DayTypeResult(manual or (DayType.HOLIDAY if holiday else DayType.FREE))
