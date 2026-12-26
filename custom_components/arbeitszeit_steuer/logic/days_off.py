"""Fixed days off every year (e.g. Christmas Eve), given by the employer.

They are no public holidays, so no holiday calendar contains them. The option
holds keys of the well-known days and other days as ``DD.MM.``.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
import re
from typing import Final

CHRISTMAS_EVE: Final = "christmas_eve"
NEW_YEARS_EVE: Final = "new_years_eve"

# Offered in the settings; (month, day) and the name shown for the day
KNOWN_DAYS: Final[dict[str, tuple[int, int]]] = {
    CHRISTMAS_EVE: (12, 24),
    NEW_YEARS_EVE: (12, 31),
}
_NAMES: Final[dict[str, dict[str, str]]] = {
    "de": {CHRISTMAS_EVE: "Heiligabend", NEW_YEARS_EVE: "Silvester", "": "Jedes Jahr frei"},
    "en": {CHRISTMAS_EVE: "Christmas Eve", NEW_YEARS_EVE: "New Year's Eve", "": "Yearly day off"},
}
_DAY_MONTH = re.compile(r"^\s*(\d{1,2})\s*\.\s*(\d{1,2})\s*\.?\s*$")


def parse_day_off(value: str) -> tuple[int, int] | None:
    """(month, day) of a known day or of ``DD.MM.``; ``None`` if it is neither."""
    if value in KNOWN_DAYS:
        return KNOWN_DAYS[value]
    if (match := _DAY_MONTH.match(value)) is None:
        return None
    day, month = int(match[1]), int(match[2])
    try:
        date(2024, month, day)  # a leap year: 29.02. is allowed
    except ValueError:
        return None
    return month, day


def normalize_days_off(values: Iterable[str]) -> list[str]:
    """Known days as their key, others as ``DD.MM.``, sorted without duplicates.

    Values that are no date are kept as they are (the settings report them).
    """
    known = {when: key for key, when in KNOWN_DAYS.items()}
    days: dict[tuple[int, int], str] = {}
    invalid: list[str] = []
    for value in values:
        if (when := parse_day_off(value)) is None:
            invalid.append(value)
        else:
            days[when] = known.get(when, f"{when[1]:02d}.{when[0]:02d}.")
    return [days[when] for when in sorted(days)] + invalid


def day_off_names(values: Iterable[str], language: str | None) -> dict[tuple[int, int], str]:
    """Name of each fixed day off by (month, day)."""
    names = _NAMES["de" if (language or "").lower().startswith("de") else "en"]
    known = {when: key for key, when in KNOWN_DAYS.items()}
    return {
        when: names[known.get(when, "")]
        for value in values
        if (when := parse_day_off(value)) is not None
    }
