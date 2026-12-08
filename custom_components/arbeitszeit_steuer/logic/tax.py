"""Tax evaluation of a calendar year.

An aid for the tax return; it does not replace tax advice.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from ..tax_params import TaxYearParameters

_CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _dec(value: float | int | str) -> Decimal:
    return Decimal(str(value))


@dataclass(frozen=True, slots=True)
class TaxInput:
    """Counted days of a year and the car/commute settings."""

    home_office_days: int
    office_days: int
    company_car_trips: int
    distance_km: int
    list_price: float
    ev_factor: float
    car_months: int  # months with company car in the year
    months_elapsed: int  # months of the year up to and including today


@dataclass(frozen=True, slots=True)
class TaxResult:
    """Tax figures of a year (EUR values rounded to cents)."""

    home_office_days_counted: int
    home_office_allowance: Decimal
    commute_allowance_per_day: Decimal
    commute_allowance: Decimal
    list_price_effective: Decimal
    flat_rate_monthly: Decimal
    flat_rate_value: Decimal  # up to today
    flat_rate_value_full_year: Decimal
    single_trip_value_per_trip: Decimal
    single_trip_trips_counted: int
    single_trip_value: Decimal
    difference: Decimal  # flat rate (up to today) minus single valuation
    remaining_trips: int


def commute_allowance_per_day(distance_km: int, params: TaxYearParameters) -> Decimal:
    """Commuting allowance for one office day (one-way distance, full km)."""
    km = max(0, int(distance_km))
    first = min(km, 20)
    rest = max(0, km - 20)
    return _dec(first) * _dec(params.commute_rate_first_20_km) + _dec(rest) * _dec(
        params.commute_rate_from_21_km
    )


def effective_list_price(list_price: float, ev_factor: float) -> Decimal:
    """List price times EV factor, rounded down to full hundred euros."""
    value = _dec(list_price) * _dec(ev_factor)
    return (value / 100).to_integral_value(rounding=ROUND_FLOOR) * 100


def compute_tax(inp: TaxInput, params: TaxYearParameters) -> TaxResult:
    """Compute the yearly tax figures."""
    ho_days = min(max(0, inp.home_office_days), params.home_office_max_days)
    home_office = _dec(ho_days) * _dec(params.home_office_rate)

    per_day = commute_allowance_per_day(inp.distance_km, params)
    commute = per_day * _dec(max(0, inp.office_days))

    lp = effective_list_price(inp.list_price, inp.ev_factor)
    km = _dec(max(0, inp.distance_km))
    monthly = lp * _dec(params.flat_rate_percent) / 100 * km
    car_months = max(0, min(12, inp.car_months))
    months_ytd = max(0, min(inp.months_elapsed, car_months))
    flat_ytd = monthly * months_ytd
    flat_full = monthly * car_months

    per_trip = lp * _dec(params.single_trip_percent) / 100 * km
    trips = max(0, inp.company_car_trips)
    trips_counted = min(trips, params.single_trip_max_trips)
    single = per_trip * trips_counted

    return TaxResult(
        home_office_days_counted=ho_days,
        home_office_allowance=_money(home_office),
        commute_allowance_per_day=_money(per_day),
        commute_allowance=_money(commute),
        list_price_effective=lp,
        flat_rate_monthly=_money(monthly),
        flat_rate_value=_money(flat_ytd),
        flat_rate_value_full_year=_money(flat_full),
        single_trip_value_per_trip=_money(per_trip),
        single_trip_trips_counted=trips_counted,
        single_trip_value=_money(single),
        difference=_money(flat_ytd) - _money(single),
        remaining_trips=max(0, params.single_trip_max_trips - trips),
    )
