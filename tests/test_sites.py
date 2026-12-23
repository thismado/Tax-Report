"""Tests for places and the three-month limit of business trips (pure logic)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from custom_components.arbeitszeit_steuer.logic.sites import (
    Address,
    SiteDay,
    expired_days,
    limit_end,
    longest_stay,
    parse_address,
    place_key,
    site_periods,
    street_name,
    town_key,
)
from custom_components.arbeitszeit_steuer.logic.travel import evaluate_trip, travel_year
from custom_components.arbeitszeit_steuer.tax_params import get_tax_parameters

TZ = ZoneInfo("Europe/Berlin")


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=TZ)


def _days(place: str, days: Iterable[date], street: str | None = None) -> list[SiteDay]:
    return [SiteDay(day, place, street) for day in days]


def _weekdays(first: date, last: date, weekdays: Iterable[int]) -> list[date]:
    wanted = set(weekdays)
    count = (last - first).days + 1
    return [d for d in (first + timedelta(n) for n in range(count)) if d.weekday() in wanted]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Musterstraße 5, 20095 Hamburg, Deutschland",
            Address("Hamburg", "Musterstraße 5"),
        ),
        ("Hafenweg 12a, D-60311 Frankfurt am Main", Address("Frankfurt am Main", "Hafenweg 12a")),
        ("Halle 3, Am Kai 1, 28195 Bremen, DE", Address("Bremen", "Halle 3, Am Kai 1")),
        ("20095 Hamburg, Deutschland", Address("Hamburg", None)),
        ("Am Kai, Bremen, Deutschland", Address("Bremen", "Am Kai")),
        ("Musterstraße 5\n20095 Hamburg\nDeutschland", Address("Hamburg", "Musterstraße 5")),
        ("unknown", None),
        ("Hamburg, Deutschland", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_address(text: str | None, expected: Address | None) -> None:
    assert parse_address(text) == expected


def test_names_and_keys() -> None:
    assert street_name("Musterstraße 5") == "Musterstraße"
    assert street_name("Hafenweg 12a") == "Hafenweg"
    assert street_name("Hafenweg 12 - 14") == "Hafenweg"
    assert street_name("Straße des 17. Juni 135") == "Straße des 17. Juni"
    assert street_name("Am Kai") == "Am Kai"
    assert place_key("Hamburg – Kunde A") == place_key(" hamburg -  Kunde a")
    assert place_key("Hamburg") != place_key("Hamburg – Kunde A")
    assert town_key("Hamburg – Kunde A") == town_key("HAMBURG") == "hamburg"
    assert town_key("Baden-Baden") == "baden-baden"


def test_longest_stay_within_working_time() -> None:
    stays = [
        (_at("2026-03-02T09:30"), "Musterstraße 5, 20095 Hamburg, Deutschland"),
        (_at("2026-03-02T12:00"), ""),  # driving
        (_at("2026-03-02T12:20"), "Hafenweg 1, 20457 Hamburg, Deutschland"),
        (_at("2026-03-02T15:00"), ""),
        (_at("2026-03-02T17:00"), "Am Kai 1, 28195 Bremen, Deutschland"),  # hotel
    ]
    work = [
        (_at("2026-03-02T07:00"), _at("2026-03-02T12:00")),
        (_at("2026-03-02T12:30"), _at("2026-03-02T18:00")),
    ]
    # 2:30 h at both addresses in Hamburg: the first one; Bremen only one hour
    assert longest_stay(stays, work) == Address("Hamburg", "Musterstraße 5")
    # back at work ten minutes earlier: longer in the second street
    longer = [work[0], (_at("2026-03-02T12:20"), _at("2026-03-02T18:00"))]
    assert longest_stay(stays, longer) == Address("Hamburg", "Hafenweg 1")
    assert longest_stay(stays, []) is None
    assert longest_stay([], work) is None


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (date(2026, 3, 1), date(2026, 5, 31)),
        (date(2026, 4, 1), date(2026, 6, 30)),
        (date(2026, 3, 2), date(2026, 6, 1)),
        (date(2026, 1, 31), date(2026, 4, 30)),
        (date(2026, 8, 31), date(2026, 11, 30)),
        (date(2026, 10, 15), date(2027, 1, 14)),
        (date(2026, 11, 29), date(2027, 2, 28)),
        (date(2026, 11, 30), date(2027, 2, 28)),
        (date(2026, 12, 1), date(2027, 2, 28)),
        (date(2027, 12, 1), date(2028, 2, 29)),
        (date(2026, 10, 1), date(2026, 12, 31)),
    ],
)
def test_limit_end(start: date, end: date) -> None:
    assert limit_end(start) == end


def test_example_of_the_wage_tax_guidelines() -> None:
    """One site three days, later two days a week; a second one from May on."""
    first = _weekdays(date(2026, 4, 1), date(2026, 4, 30), (0, 1, 2, 3, 4))
    first += _weekdays(date(2026, 5, 1), date(2026, 7, 31), (0, 1))
    second = _weekdays(date(2026, 4, 1), date(2026, 4, 30), ())
    second += _weekdays(date(2026, 5, 1), date(2026, 7, 31), (2, 3, 4))
    periods = {p.place: p for p in site_periods(_days("Werk A", first) + _days("Werk B", second))}
    # from April 1st, two days a week in May do not stop it
    assert (periods["Werk A"].start, periods["Werk A"].end) == (
        date(2026, 4, 1),
        date(2026, 6, 30),
    )
    # May 1st is a Friday: the first week with three days begins on May 6th
    assert periods["Werk B"].start == date(2026, 5, 6)
    assert periods["Werk B"].end == date(2026, 8, 5)


def test_period_needs_a_week_with_three_days() -> None:
    twice = _weekdays(date(2026, 1, 5), date(2026, 12, 31), (0, 1))
    (period,) = site_periods(_days("Hamburg", twice))
    assert period.start is None and period.end is None
    assert not period.expired(date(2026, 12, 31))

    # Thursday to Tuesday: never three days in the same week
    spread = [date(2026, 3, 5), date(2026, 3, 6), date(2026, 3, 9), date(2026, 3, 10)]
    assert site_periods(_days("Hamburg", spread))[0].start is None
    # a day less before the weekend, three days after it: begins on Monday
    (period,) = site_periods(_days("Hamburg", [*spread, date(2026, 3, 11)]))
    assert period.start == date(2026, 3, 9)
    # a weekend at the hotel is no working day
    weekend = [
        SiteDay(date(2026, 3, 6), "Hamburg"),
        SiteDay(date(2026, 3, 7), "Hamburg", working=False),
        SiteDay(date(2026, 3, 8), "Hamburg", working=False),
    ]
    (period,) = site_periods(weekend)
    assert (period.start, period.days) == (None, 1)


def test_interruption_of_four_weeks_begins_anew() -> None:
    week = _weekdays(date(2026, 3, 2), date(2026, 3, 6), range(5))
    # last visit on Friday, back on a Saturday: 28 days in between
    back = date(2026, 4, 4)
    assert (back - week[-1]).days == 29
    periods = site_periods(_days("Hamburg", [*week, back]))
    assert [(p.first, p.last) for p in periods] == [(week[0], week[-1]), (back, back)]
    assert periods[0].restart == back
    # one day earlier: 27 days are not enough
    periods = site_periods(_days("Hamburg", [*week, back - timedelta(1)]))
    assert len(periods) == 1
    assert periods[0].start == date(2026, 3, 2)


def test_places_are_separate_and_streets_collected() -> None:
    week = _weekdays(date(2026, 3, 2), date(2026, 3, 6), range(5))
    days = [
        *_days("Hamburg", week[:2], "Musterstraße 5"),
        *_days("hamburg", week[2:3], "Hafenweg 1"),
        *_days("Hamburg", week[3:4], "Hafenweg 3"),
        *_days("Hamburg – Kunde B", week[4:]),
    ]
    periods = {p.place: p for p in site_periods(days)}
    assert set(periods) == {"Hamburg", "Hamburg – Kunde B"}
    assert periods["Hamburg"].days == 4
    assert periods["Hamburg"].streets == ("Musterstraße", "Hafenweg")
    assert periods["Hamburg – Kunde B"].start is None


def test_expired_days_of_a_trip() -> None:
    """Days without a place go with the nearest working day of the trip."""
    history = _days("Hamburg", _weekdays(date(2026, 3, 2), date(2026, 5, 29), range(5)))
    trip = [date(2026, 5, 31) + timedelta(n) for n in range(5)]  # Sunday to Thursday
    placed = {d: SiteDay(d, "Hamburg") for d in trip[1:4]}
    periods = site_periods([*history, *placed.values()])
    assert periods[0].end == date(2026, 6, 1)
    # Monday is the last day; the way back on Thursday is over, too
    assert expired_days(trip, placed, periods) == {trip[2], trip[3], trip[4]}
    # another customer
    other = {d: SiteDay(d, "Hamburg – Kunde B") for d in trip[1:4]}
    assert expired_days(trip, other, site_periods([*history, *other.values()])) == frozenset()
    # no place at all: nothing is cut
    assert expired_days(trip, {}, periods) == frozenset()


def test_expired_weekend_without_work() -> None:
    history = _days("Hamburg", _weekdays(date(2026, 3, 2), date(2026, 6, 5), range(5)))
    saturday = {date(2026, 6, 13): SiteDay(date(2026, 6, 13), "Hamburg", working=False)}
    periods = site_periods([*history, *saturday.values()])
    assert periods[0].last == date(2026, 6, 5)
    assert expired_days(saturday, saturday, periods) == set(saturday)
    # after four weeks without a visit it is a new activity
    later = {date(2026, 7, 4): SiteDay(date(2026, 7, 4), "Hamburg", working=False)}
    assert expired_days(later, later, periods) == frozenset()


def test_trip_after_the_limit() -> None:
    """No allowance and no tax-free reimbursement on the days after it."""
    expired = {date(2026, 6, 2), date(2026, 6, 3)}
    trip = evaluate_trip(
        _at("2026-06-01T07:00"),
        _at("2026-06-03T19:00"),
        TZ,
        get_tax_parameters,
        expired=expired,
    )
    assert [d.allowance for d in trip.days] == [Decimal("14.0"), 0, 0]
    assert [d.expired for d in trip.days] == [False, True, True]
    assert (trip.cut, trip.net, trip.reimbursed) == (0, 14, 14)
    # the meals stay visible: they count again when the place is corrected
    assert [d.meals for d in trip.days] == ["", "f", "f"]
    year = travel_year(2026, [trip])
    assert (year.days_partial, year.days_full, year.days_expired) == (1, 0, 2)
    assert year.multi_day_trips == 1

    # a short day has no allowance anyway
    short = evaluate_trip(
        _at("2026-06-02T08:00"),
        _at("2026-06-02T12:00"),
        TZ,
        get_tax_parameters,
        expired=expired,
    )
    assert not short.days[0].expired
