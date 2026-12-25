"""Tests for the tax evaluation (210 day and 180 trip caps included)."""

from __future__ import annotations

from decimal import Decimal

from custom_components.arbeitszeit_steuer.logic.tax import (
    TaxInput,
    commute_allowance_per_day,
    compute_tax,
    effective_list_price,
)
from custom_components.arbeitszeit_steuer.tax_params import (
    DEFAULT_TAX_PARAMETERS,
    default_parameters,
    get_tax_parameters,
)

P2025 = get_tax_parameters(2025)
P2026 = get_tax_parameters(2026)


def _input(**kwargs) -> TaxInput:
    base = {
        "home_office_days": 112,
        "office_days": 86,
        "company_car_trips": 74,
        "distance_km": 25,
        "list_price": 50000,
        "ev_factor": 0.25,
        "car_months": 12,
        "months_elapsed": 12,
    }
    base.update(kwargs)
    return TaxInput(**base)


def test_example_from_dashboard_sketch() -> None:
    """The example values shown in the UI sketch."""
    result = compute_tax(_input(), P2026)
    assert result.home_office_allowance == Decimal("672.00")
    assert result.commute_allowance_per_day == Decimal("9.50")
    assert result.commute_allowance == Decimal("817.00")
    assert result.list_price_effective == Decimal("12500")
    assert result.flat_rate_monthly == Decimal("93.75")
    assert result.flat_rate_value == Decimal("1125.00")
    assert result.single_trip_value_per_trip == Decimal("6.25")
    assert result.single_trip_value == Decimal("462.50")
    assert result.difference == Decimal("662.50")
    assert result.remaining_trips == 106


def test_home_office_cap_210_days() -> None:
    """At most 210 home office days count."""
    assert compute_tax(_input(home_office_days=209), P2026).home_office_allowance == Decimal(
        "1254.00"
    )
    result = compute_tax(_input(home_office_days=250), P2026)
    assert result.home_office_days_counted == 210
    assert result.home_office_allowance == Decimal("1260.00")


def test_single_trip_cap_180_trips() -> None:
    """At most 180 trips count for the single valuation."""
    result = compute_tax(_input(company_car_trips=180), P2026)
    assert result.single_trip_trips_counted == 180
    assert result.single_trip_value == Decimal("1125.00")
    assert result.remaining_trips == 0
    result = compute_tax(_input(company_car_trips=200), P2026)
    assert result.single_trip_trips_counted == 180
    assert result.single_trip_value == Decimal("1125.00")
    assert result.remaining_trips == 0
    # 180 trips * 0.002 % equals 12 months * 0.03 % -> no advantage left
    assert result.difference == Decimal("0.00")


def test_commute_2025_tiers() -> None:
    """2025: 0.30 EUR for km 1-20, 0.38 EUR from km 21."""
    assert commute_allowance_per_day(25, P2025) == Decimal("7.90")
    assert commute_allowance_per_day(20, P2025) == Decimal("6.00")
    assert commute_allowance_per_day(10, P2025) == Decimal("3.00")


def test_commute_2026_from_first_km() -> None:
    """2026: 0.38 EUR from the first km."""
    assert commute_allowance_per_day(25, P2026) == Decimal("9.50")
    assert commute_allowance_per_day(10, P2026) == Decimal("3.80")
    assert commute_allowance_per_day(0, P2026) == Decimal("0")


def test_effective_list_price_rounded_down_to_hundreds() -> None:
    """List price times factor, rounded down to full 100 EUR."""
    assert effective_list_price(50123, 0.25) == Decimal("12500")
    assert effective_list_price(45999, 0.5) == Decimal("22900")
    assert effective_list_price(41990, 1) == Decimal("41900")
    assert effective_list_price(0, 0.25) == Decimal("0")


def test_flat_rate_up_to_today_and_full_year() -> None:
    """The flat rate is counted up to the current month and projected."""
    result = compute_tax(_input(months_elapsed=3, company_car_trips=10), P2026)
    assert result.flat_rate_value == Decimal("281.25")
    assert result.flat_rate_value_full_year == Decimal("1125.00")
    assert result.single_trip_value == Decimal("62.50")
    assert result.difference == Decimal("218.75")


def test_car_months_limit_flat_rate() -> None:
    """A car for 6 months only."""
    result = compute_tax(_input(car_months=6, months_elapsed=12), P2026)
    assert result.flat_rate_value == Decimal("562.50")
    assert result.flat_rate_value_full_year == Decimal("562.50")


def test_no_car() -> None:
    """Without list price all car values are zero."""
    result = compute_tax(_input(list_price=0), P2026)
    assert result.flat_rate_value == Decimal("0.00")
    assert result.single_trip_value == Decimal("0.00")
    assert result.difference == Decimal("0.00")


def test_2027_has_own_values_like_2026() -> None:
    """2027 is a checked year of its own with the rates of 2026."""
    assert 2027 in DEFAULT_TAX_PARAMETERS
    assert default_parameters(2027).year == 2027
    assert default_parameters(2027).as_dict() == P2026.as_dict()


def test_overrides_and_fallback_years() -> None:
    """Overrides per year; unknown years use the closest earlier year."""
    params = get_tax_parameters(
        2026, {"2026": {"home_office_rate": "7", "home_office_max_days": "200"}}
    )
    assert params.home_office_rate == 7.0
    assert params.home_office_max_days == 200
    assert params.commute_rate_first_20_km == 0.38
    assert default_parameters(2028).commute_rate_first_20_km == 0.38
    assert default_parameters(2028).year == 2028
    assert default_parameters(2020).commute_rate_first_20_km == 0.30
    result = compute_tax(_input(home_office_days=250), params)
    assert result.home_office_allowance == Decimal("1400.00")
