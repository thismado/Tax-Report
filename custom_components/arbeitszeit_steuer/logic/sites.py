"""Places of business trips and the three-month limit (Dreimonatsfrist).

Meal allowances are only granted for the first three months of a longer
activity at the same place of work (§ 9 Abs. 4a Satz 6 and 7 EStG):

* The period begins on the first day of the first week (Monday to Sunday)
  with at least three working days at the place. Weeks with one or two days
  before that do not start it.
* It ends after three calendar months, whatever the number of days in it.
  Once it runs, later weeks with one or two days do not stop it.
* It begins anew after an interruption of at least four weeks; the reason
  does not matter.

Days are grouped by the place as entered, usually the town. That is stricter
than the law (several customers in a town are separate places of work), so
the user can tell them apart ("Hamburg – Kunde A").

An aid for the tax return; it does not replace tax advice.
"""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re

# working days in one week from which the activity counts as a longer one
MIN_DAYS_PER_WEEK = 3
LIMIT_MONTHS = 3
# days without a visit that count as an interruption ("at least four weeks")
INTERRUPTION_DAYS = 28

_POSTCODE_TOWN = re.compile(r"^(?:[A-Z]{1,3}-)?\d{4,5}\s+(?P<town>\D.*)$")
_HOUSE_NUMBER = re.compile(r"\s+\d+\s*[a-zA-Z]?(?:\s*[-–/+]\s*\d+\s*[a-zA-Z]?)*$")
_DASHES = re.compile(r"\s*[-–—]\s*")


# ---------------------------------------------------------------------------
# Addresses and places
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Address:
    """Town and street of an address."""

    town: str
    street: str | None = None


def parse_address(text: str | None) -> Address | None:
    """Town and street from "Strasse 1, 20095 Hamburg, Deutschland".

    The part with the postcode names the town. Without a postcode the last
    but one of at least three parts is taken; anything else is no address.
    """
    parts = [p.strip() for p in re.split(r"[,\n]", text or "") if p.strip()]
    for index, part in enumerate(parts):
        if match := _POSTCODE_TOWN.match(part):
            return Address(match["town"].strip(), ", ".join(parts[:index]) or None)
    if len(parts) >= 3:
        return Address(parts[-2], ", ".join(parts[:-2]))
    return None


def street_name(street: str) -> str:
    """Street without the house number ("Hafenweg 12a" → "Hafenweg")."""
    return _HOUSE_NUMBER.sub("", street).strip() or street


def place_key(place: str) -> str:
    """Comparison key: ignores case, spacing and the kind of dash."""
    return " ".join(_DASHES.sub(" - ", place).split()).casefold()


def town_key(place: str) -> str:
    """Key of the town in a place with an addition ("Hamburg – Kunde A")."""
    return re.split(r"\s[-–—]\s|[,(/]", place, maxsplit=1)[0].strip().casefold()


def longest_stay(
    stays: Sequence[tuple[datetime, str]],
    spans: Iterable[tuple[datetime, datetime]],
) -> Address | None:
    """Where the car stood longest within ``spans`` (the working time of a day).

    ``stays`` are the addresses in the order they were reached, each valid
    until the next one; an empty address means driving or no trip location.
    The town counts first, then the street with the longest stay in it.
    """
    towns: dict[str, timedelta] = defaultdict(timedelta)
    streets: dict[tuple[str, str | None], timedelta] = defaultdict(timedelta)
    names: dict[str, str] = {}
    for start, end in spans:
        for index, (reached, text) in enumerate(stays):
            left = stays[index + 1][0] if index + 1 < len(stays) else end
            duration = min(end, left) - max(start, reached)
            if duration <= timedelta(0) or (address := parse_address(text)) is None:
                continue
            key = place_key(address.town)
            names.setdefault(key, address.town)
            towns[key] += duration
            streets[key, address.street] += duration
    if not towns:
        return None
    best = max(towns, key=lambda k: towns[k])
    street = max((k for k in streets if k[0] == best), key=lambda k: streets[k])[1]
    return Address(names[best], street)


# ---------------------------------------------------------------------------
# Three-month limit
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class SiteDay:
    """A day of a business trip with a known place."""

    day: date
    place: str
    street: str | None = None
    working: bool = True  # False: e.g. a weekend at the hotel

    @property
    def key(self) -> str:
        """Comparison key of the place."""
        return place_key(self.place)


@dataclass(frozen=True, slots=True)
class SitePeriod:
    """Working days at one place without an interruption of four weeks."""

    place: str  # latest spelling
    first: date
    last: date
    days: int
    start: date | None  # begin of the three months (None: not begun)
    streets: tuple[str, ...] = ()  # different streets, without house numbers

    @property
    def key(self) -> str:
        """Comparison key of the place."""
        return place_key(self.place)

    @property
    def end(self) -> date | None:
        """Last day with an allowance."""
        return limit_end(self.start) if self.start else None

    @property
    def restart(self) -> date:
        """First day on which a new visit begins a new period."""
        return self.last + timedelta(days=INTERRUPTION_DAYS + 1)

    def expired(self, day: date) -> bool:
        """Whether there is no allowance any more on ``day``."""
        return self.end is not None and day > self.end


def limit_end(start: date) -> date:
    """Last day of the three months beginning on ``start`` (§§ 187, 188 BGB).

    The day before the one with the same number; if the month is too short
    its last day.
    """
    offset = start.month - 1 + LIMIT_MONTHS
    if start.day == 1:
        offset -= 1
    year, month = start.year + offset // 12, offset % 12 + 1
    last = monthrange(year, month)[1]
    return date(year, month, last if start.day == 1 else min(start.day - 1, last))


def _begin(days: Sequence[date]) -> date | None:
    """First day of the first week with enough days."""
    weeks: dict[tuple[int, int], list[date]] = defaultdict(list)
    for day in days:
        weeks[day.isocalendar()[:2]].append(day)
    for week in sorted(weeks):
        if len(weeks[week]) >= MIN_DAYS_PER_WEEK:
            return weeks[week][0]
    return None


def site_periods(days: Iterable[SiteDay]) -> list[SitePeriod]:
    """Periods of all places, sorted by place and time."""
    by_place: dict[str, dict[date, list[SiteDay]]] = defaultdict(lambda: defaultdict(list))
    for item in days:
        if item.working:
            by_place[item.key][item.day].append(item)

    result: list[SitePeriod] = []
    for _key, visits in sorted(by_place.items()):
        block: list[date] = []
        blocks = [block]
        for day in sorted(visits):
            if block and (day - block[-1]).days > INTERRUPTION_DAYS:
                block = []
                blocks.append(block)
            block.append(day)
        for block in blocks:
            items = [item for day in block for item in visits[day]]
            streets = dict.fromkeys(street_name(i.street) for i in items if i.street)
            result.append(
                SitePeriod(
                    place=items[-1].place,
                    first=block[0],
                    last=block[-1],
                    days=len(block),
                    start=_begin(block),
                    streets=tuple(streets),
                )
            )
    return result


def _anchor(day: date, placed: Mapping[date, SiteDay]) -> SiteDay | None:
    """Working day of the trip whose place applies to ``day``."""
    own = placed.get(day)
    if own is not None and own.working:
        return own
    near = [d for d in placed.values() if d.working and (own is None or d.key == own.key)]
    if not near:
        return own
    return min(near, key=lambda d: (abs((d.day - day).days), d.day > day))


def expired_days(
    days: Iterable[date], placed: Mapping[date, SiteDay], periods: Iterable[SitePeriod]
) -> frozenset[date]:
    """Days of one trip without an allowance because the three months are over.

    A day without a place of its own (travel, a weekend at the hotel) goes
    with the nearest working day of the trip.
    """
    by_place: dict[str, list[SitePeriod]] = defaultdict(list)
    for period in periods:
        by_place[period.key].append(period)
    result: set[date] = set()
    for day in days:
        anchor = _anchor(day, placed)
        if anchor is None:
            continue
        for period in by_place[anchor.key]:
            reach = period.last if anchor.working else period.restart - timedelta(days=1)
            if period.first <= anchor.day <= reach:
                if period.expired(day):
                    result.add(day)
                break
    return frozenset(result)
