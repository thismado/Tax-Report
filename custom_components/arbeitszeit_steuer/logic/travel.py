"""Business trips: meal allowances per calendar day (Verpflegungspauschalen).

Rules (Germany, domestic trips, § 9 Abs. 4a EStG):

* One-day trip (no overnight stay): more than 8 hours away from home and the
  first place of work → partial allowance (14 €).
* A trip over midnight without an overnight stay counts as a one-day trip on
  the day with the longer absence (total absence more than 8 hours).
* Trip with overnight stay: the first and the last day get the partial
  allowance without a minimum duration, every day in between the full one
  (28 €).
* Meals provided by the employer reduce the allowance of that day by a share
  of the *full* daily allowance (breakfast 20 %, lunch and dinner 40 % each),
  but never below zero.
* Only the part not reimbursed tax-free by the employer is deductible.
* After three months at the same place there is no allowance any more; the
  days concerned come from ``sites.py``.

Trips abroad are not handled.
An aid for the tax return; it does not replace tax advice.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from ..tax_params import TaxYearParameters
from .split import local_midnight

_CENT = Decimal("0.01")
_ZERO = Decimal(0)

MEAL_BREAKFAST = "f"
MEAL_LUNCH = "m"
MEAL_DINNER = "a"
MEALS = (MEAL_BREAKFAST, MEAL_LUNCH, MEAL_DINNER)

REIMBURSE_FULL = "full"
REIMBURSE_NONE = "none"


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _dec(value: float | int | str) -> Decimal:
    return Decimal(str(value))


def normalize_meals(value: str | None) -> str:
    """Meal letters of a day in a fixed order without duplicates ("af" → "fa")."""
    text = (value or "").lower()
    return "".join(m for m in MEALS if m in text)


class TripDayKind(StrEnum):
    """Role of a calendar day within a trip."""

    SINGLE = "single"  # one-day trip (also: over midnight without overnight stay)
    FIRST = "first"  # day of departure of a trip with overnight stay (Anreisetag)
    FULL = "full"  # day in between, 24 hours away
    LAST = "last"  # day of return of a trip with overnight stay (Abreisetag)
    NONE = "none"  # part of a trip over midnight that does not count


@dataclass(frozen=True, slots=True)
class TripDay:
    """One calendar day of a trip."""

    day: date
    kind: TripDayKind
    minutes: int  # absence on this day
    allowance: Decimal  # before meal cuts
    meals: str  # provided meals ("f", "m", "a")
    cut: Decimal
    reimbursed: Decimal
    expired: bool = False  # no allowance any more: three months at the place are over

    @property
    def net(self) -> Decimal:
        """Allowance after meal cuts."""
        return self.allowance - self.cut

    @property
    def deductible(self) -> Decimal:
        """Part of the net allowance that was not reimbursed."""
        return max(_ZERO, self.net - self.reimbursed)


@dataclass(frozen=True, slots=True)
class TripResult:
    """Evaluation of one trip."""

    start: datetime
    end: datetime
    overnight: bool
    days: tuple[TripDay, ...]

    @property
    def multi_day(self) -> bool:
        """Trip with overnight stay."""
        return self.overnight

    @property
    def allowance(self) -> Decimal:
        return sum((d.allowance for d in self.days), _ZERO)

    @property
    def cut(self) -> Decimal:
        return sum((d.cut for d in self.days), _ZERO)

    @property
    def net(self) -> Decimal:
        return sum((d.net for d in self.days), _ZERO)

    @property
    def reimbursed(self) -> Decimal:
        return sum((d.reimbursed for d in self.days), _ZERO)

    @property
    def deductible(self) -> Decimal:
        return sum((d.deductible for d in self.days), _ZERO)


def local_dates(start: datetime, end: datetime, tz: tzinfo) -> list[date]:
    """Local calendar days touched by ``start``..``end``."""
    first = start.astimezone(tz).date()
    last = end.astimezone(tz).date()
    if end > start and end.astimezone(tz) == local_midnight(last, tz):
        # ending exactly at midnight does not touch the next day
        last -= timedelta(days=1)
    days: list[date] = []
    day = first
    while day <= max(first, last):
        days.append(day)
        day += timedelta(days=1)
    return days


def is_overnight(start: datetime, end: datetime, tz: tzinfo, overnight: bool | None) -> bool:
    """Whether the trip has an overnight stay (automatic: return on a later day)."""
    several_days = len(local_dates(start, end, tz)) > 1
    if overnight is None:
        return several_days
    return overnight and several_days


def default_meals(days: list[date], overnight: bool, breakfast: bool) -> dict[date, str]:
    """Provided meals if not entered: breakfast on every morning after a night."""
    if not (overnight and breakfast):
        return {}
    return {day: MEAL_BREAKFAST for day in days[1:]}


def _minutes_on(day: date, start: datetime, end: datetime, tz: tzinfo) -> int:
    day_start = local_midnight(day, tz)
    day_end = local_midnight(day + timedelta(days=1), tz)
    part = min(end, day_end) - max(start, day_start)
    return max(0, int(part.total_seconds() // 60))


def _cut(meals: str, allowance: Decimal, params: TaxYearParameters) -> Decimal:
    if allowance <= 0 or not meals:
        return _ZERO
    full = _dec(params.meal_allowance_full)
    percent = _ZERO
    for meal in meals:
        if meal == MEAL_BREAKFAST:
            percent += _dec(params.meal_cut_breakfast_percent)
        elif meal in (MEAL_LUNCH, MEAL_DINNER):
            percent += _dec(params.meal_cut_main_percent)
    return min(allowance, _money(full * percent / 100))


def evaluate_trip(
    start: datetime,
    end: datetime,
    tz: tzinfo,
    params_for: Callable[[int], TaxYearParameters],
    *,
    overnight: bool | None = None,
    meals: Mapping[date, str] | None = None,
    breakfast_default: bool = True,
    reimbursed: float | None = None,
    reimbursement: str = REIMBURSE_FULL,
    expired: Collection[date] = (),
) -> TripResult:
    """Allowance, meal cuts and reimbursement per calendar day of a trip.

    ``meals`` ``None`` uses the default (breakfast after every night if
    ``breakfast_default``). ``reimbursed`` ``None`` uses ``reimbursement``:
    the employer pays the full net allowance or nothing. An explicit amount
    is assigned to the days in order, up to their net allowance. ``expired``
    are the days after the three-month limit; they get no allowance.
    """
    days = local_dates(start, end, tz)
    stay = is_overnight(start, end, tz, overnight)
    minutes = {day: _minutes_on(day, start, end, tz) for day in days}
    provided = (
        default_meals(days, stay, breakfast_default)
        if meals is None
        else {d: normalize_meals(m) for d, m in meals.items()}
    )

    kinds: dict[date, TripDayKind] = {}
    allowances: dict[date, Decimal] = {}
    if stay:
        for index, day in enumerate(days):
            params = params_for(day.year)
            if index == 0:
                kinds[day], value = TripDayKind.FIRST, params.meal_allowance_partial
            elif index == len(days) - 1:
                kinds[day], value = TripDayKind.LAST, params.meal_allowance_partial
            else:
                kinds[day], value = TripDayKind.FULL, params.meal_allowance_full
            allowances[day] = _dec(value)
    else:
        total = max(0, int((end - start).total_seconds() // 60))
        # the day with the longer absence counts (the first one on a tie)
        counted = max(days, key=lambda d: (minutes[d], -d.toordinal()))
        params = params_for(counted.year)
        for day in days:
            kinds[day] = TripDayKind.SINGLE if day == counted else TripDayKind.NONE
            allowances[day] = _ZERO
        if total > round(params.meal_min_hours * 60):
            allowances[counted] = _dec(params.meal_allowance_partial)

    remaining = None if reimbursed is None else _money(max(_ZERO, _dec(reimbursed)))
    result: list[TripDay] = []
    for day in days:
        over = day in expired and allowances[day] > 0
        allowance = _ZERO if over else allowances[day]
        # the meals of an expired day are kept: they count again if the place is corrected
        meal_text = provided.get(day, "") if allowances[day] > 0 else ""
        cut = _cut(meal_text, allowance, params_for(day.year))
        net = allowance - cut
        if remaining is None:
            paid = net if reimbursement == REIMBURSE_FULL else _ZERO
        else:
            paid = min(net, remaining)
            remaining -= paid
        result.append(
            TripDay(
                day=day,
                kind=kinds[day],
                minutes=minutes[day],
                allowance=allowance,
                meals=meal_text,
                cut=cut,
                reimbursed=paid,
                expired=over,
            )
        )
    return TripResult(start=start, end=end, overnight=stay, days=tuple(result))


@dataclass(frozen=True, slots=True)
class TravelYear:
    """Business trips of a calendar year (days up to ``until``)."""

    single_trips: int = 0  # one-day trips started in the year
    multi_day_trips: int = 0  # trips with overnight stay started in the year
    days_partial: int = 0  # days with the partial allowance (14 €)
    days_full: int = 0  # days with the full allowance (28 €)
    days_expired: int = 0  # days without an allowance after three months
    allowance: Decimal = _ZERO
    cut: Decimal = _ZERO
    net: Decimal = _ZERO
    reimbursed: Decimal = _ZERO
    deductible: Decimal = _ZERO

    @property
    def trips(self) -> int:
        """All trips started in the year."""
        return self.single_trips + self.multi_day_trips


def travel_year(year: int, trips: Iterable[TripResult], until: date | None = None) -> TravelYear:
    """Sum the trips of ``year``; days are assigned to their calendar year."""
    single = multi = partial = full = expired = 0
    allowance = cut = net = reimbursed = deductible = _ZERO
    for trip in trips:
        counted = [d for d in trip.days if d.day.year == year and (until is None or d.day <= until)]
        first = trip.days[0].day if trip.days else None
        if first is not None and first.year == year and (until is None or first <= until):
            if trip.overnight:
                multi += 1
            else:
                single += 1
        for day in counted:
            if day.expired:
                expired += 1
            if day.allowance <= 0:
                continue
            if day.kind == TripDayKind.FULL:
                full += 1
            else:
                partial += 1
            allowance += day.allowance
            cut += day.cut
            net += day.net
            reimbursed += day.reimbursed
            deductible += day.deductible
    return TravelYear(
        single_trips=single,
        multi_day_trips=multi,
        days_partial=partial,
        days_full=full,
        days_expired=expired,
        allowance=_money(allowance),
        cut=_money(cut),
        net=_money(net),
        reimbursed=_money(reimbursed),
        deductible=_money(deductible),
    )
