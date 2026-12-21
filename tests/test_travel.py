"""Tests for the meal allowances of business trips (pure logic)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from custom_components.arbeitszeit_steuer.logic.travel import (
    REIMBURSE_NONE,
    TripDayKind,
    evaluate_trip,
    local_dates,
    normalize_meals,
    travel_year,
)
from custom_components.arbeitszeit_steuer.tax_params import get_tax_parameters

TZ = ZoneInfo("Europe/Berlin")


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=TZ)


def _params(year: int):
    return get_tax_parameters(year)


def _trip(start: str, end: str, **kwargs):
    kwargs.setdefault("reimbursement", REIMBURSE_NONE)
    return evaluate_trip(_at(start), _at(end), TZ, _params, **kwargs)


def test_one_day_trip_needs_more_than_eight_hours() -> None:
    short = _trip("2026-03-02T08:00", "2026-03-02T16:00")
    assert not short.overnight
    assert [d.kind for d in short.days] == [TripDayKind.SINGLE]
    assert short.allowance == 0

    long = _trip("2026-03-02T07:00", "2026-03-02T15:01")
    assert long.allowance == Decimal("14.00")
    assert long.days[0].minutes == 481
    # no default breakfast on a one-day trip
    assert long.cut == 0
    assert long.deductible == Decimal("14.00")


def test_over_midnight_without_overnight_stay() -> None:
    # 14:00-02:00: 10 h on the first day, 2 h on the second
    trip = _trip("2026-03-02T14:00", "2026-03-03T02:00", overnight=False)
    assert not trip.overnight
    assert [d.kind for d in trip.days] == [TripDayKind.SINGLE, TripDayKind.NONE]
    assert [d.allowance for d in trip.days] == [Decimal("14.00"), Decimal(0)]

    # 20:00-07:00: the second day has the longer absence
    trip = _trip("2026-03-02T20:00", "2026-03-03T07:00", overnight=False)
    assert [d.kind for d in trip.days] == [TripDayKind.NONE, TripDayKind.SINGLE]
    assert trip.allowance == Decimal("14.00")


def test_two_three_and_five_day_trips() -> None:
    two = _trip("2026-03-02T07:00", "2026-03-03T19:00", meals={})
    assert two.overnight
    assert [d.kind for d in two.days] == [TripDayKind.FIRST, TripDayKind.LAST]
    assert two.allowance == Decimal("28.00")

    three = _trip("2026-03-02T07:00", "2026-03-04T19:00", meals={})
    assert [d.allowance for d in three.days] == [Decimal("14.0"), Decimal("28.0"), Decimal("14.0")]
    assert three.allowance == Decimal("56.00")

    # first and last day count without a minimum duration
    five = _trip("2026-03-02T22:00", "2026-03-06T00:30", meals={})
    assert [d.kind for d in five.days] == [
        TripDayKind.FIRST,
        TripDayKind.FULL,
        TripDayKind.FULL,
        TripDayKind.FULL,
        TripDayKind.LAST,
    ]
    assert five.allowance == Decimal("112.00")


def test_default_breakfast_after_every_night() -> None:
    trip = _trip("2026-03-02T07:00", "2026-03-04T19:00")
    assert [d.meals for d in trip.days] == ["", "f", "f"]
    assert [d.cut for d in trip.days] == [Decimal(0), Decimal("5.60"), Decimal("5.60")]
    assert trip.net == Decimal("44.80")

    without = _trip("2026-03-02T07:00", "2026-03-04T19:00", breakfast_default=False)
    assert without.cut == 0


def test_meals_per_day_and_cut_not_below_zero() -> None:
    trip = _trip(
        "2026-03-02T07:00",
        "2026-03-04T19:00",
        meals={date(2026, 3, 2): "a", date(2026, 3, 3): "fma", date(2026, 3, 4): "fm"},
    )
    # first day: dinner 11.20 of 14; second: 5.60 + 2 * 11.20 = 28; last: capped at 14
    assert [d.cut for d in trip.days] == [Decimal("11.20"), Decimal("28.00"), Decimal("14.0")]
    assert [d.net for d in trip.days] == [Decimal("2.80"), Decimal(0), Decimal(0)]
    assert normalize_meals("AF f") == "fa"


def test_reimbursement() -> None:
    full = evaluate_trip(_at("2026-03-02T07:00"), _at("2026-03-04T19:00"), TZ, _params)
    assert full.net == Decimal("44.80")
    assert full.reimbursed == Decimal("44.80")
    assert full.deductible == 0

    none = _trip("2026-03-02T07:00", "2026-03-04T19:00")
    assert none.reimbursed == 0
    assert none.deductible == Decimal("44.80")

    # an explicit amount is assigned to the days in order
    part = _trip("2026-03-02T07:00", "2026-03-04T19:00", reimbursed=20)
    assert [d.reimbursed for d in part.days] == [Decimal("14.00"), Decimal("6.00"), Decimal(0)]
    assert part.deductible == Decimal("24.80")


def test_trip_over_the_turn_of_the_year() -> None:
    trip = _trip("2025-12-30T08:00", "2026-01-02T18:00", meals={})
    y2025 = travel_year(2025, [trip])
    y2026 = travel_year(2026, [trip])
    assert (y2025.multi_day_trips, y2025.days_partial, y2025.days_full) == (1, 1, 1)
    assert y2025.allowance == Decimal("42.00")
    assert (y2026.multi_day_trips, y2026.days_partial, y2026.days_full) == (0, 1, 1)
    assert y2026.allowance == Decimal("42.00")


def test_travel_year_sums_and_until() -> None:
    trips = [
        _trip("2026-03-02T07:00", "2026-03-02T17:00"),  # 14
        _trip("2026-03-03T09:00", "2026-03-03T12:00"),  # short: 0, still a trip
        _trip("2026-03-09T07:00", "2026-03-11T19:00"),  # 14 + 28 + 14 - 2 * 5.60
    ]
    year = travel_year(2026, trips)
    assert (year.single_trips, year.multi_day_trips, year.trips) == (2, 1, 3)
    assert (year.days_partial, year.days_full) == (3, 1)
    assert year.allowance == Decimal("70.00")
    assert year.cut == Decimal("11.20")
    assert year.deductible == Decimal("58.80")

    until = travel_year(2026, trips, until=date(2026, 3, 10))
    assert (until.multi_day_trips, until.days_partial, until.days_full) == (1, 2, 1)


def test_changed_year_parameters() -> None:
    overrides = {"2026": {"meal_allowance_partial": 16, "meal_allowance_full": 32}}

    def params(year: int):
        return get_tax_parameters(year, overrides)

    trip = evaluate_trip(
        _at("2026-03-02T07:00"),
        _at("2026-03-04T19:00"),
        TZ,
        params,
        reimbursement=REIMBURSE_NONE,
    )
    assert trip.allowance == Decimal("64.00")
    # 20 % of 32
    assert trip.cut == Decimal("12.80")


def test_local_dates_end_at_midnight() -> None:
    assert local_dates(_at("2026-03-02T08:00"), _at("2026-03-03T00:00"), TZ) == [date(2026, 3, 2)]
