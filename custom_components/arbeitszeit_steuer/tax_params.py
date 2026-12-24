"""Tax parameters per calendar year.

This is the single place where tax rates live. Values can be overridden per
year in the options flow; the overrides are stored in the config entry options
under ``tax_overrides`` (``{"2026": {"home_office_rate": 6.0, ...}}``).

The figures are an aid for the tax return and do not replace tax advice.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any


@dataclass(frozen=True, slots=True)
class TaxYearParameters:
    """Tax parameters of one calendar year."""

    year: int
    # Home office day allowance (Homeoffice-Tagespauschale)
    home_office_rate: float
    home_office_max_days: int
    # Commuting allowance (Entfernungspauschale), EUR per km of the one-way
    # distance and office day: km 1-20 and from km 21
    commute_rate_first_20_km: float
    commute_rate_from_21_km: float
    # Company car, way between home and first place of work
    flat_rate_percent: float  # 0.03 % of the list price per km and month
    single_trip_percent: float  # 0.002 % of the list price per km and trip
    single_trip_max_trips: int  # at most 180 trips per year
    # Months with a company car in this year (not a tax rate, but per year)
    car_months: int = 12
    # Business trips (Verpflegungspauschalen, domestic): partial allowance for
    # one-day trips over the minimum hours and for the first/last day of a
    # trip with overnight stay, full allowance for days in between; provided
    # meals cut a share of the full allowance
    meal_allowance_partial: float = 14.0
    meal_allowance_full: float = 28.0
    meal_min_hours: float = 8.0
    meal_cut_breakfast_percent: float = 20.0
    meal_cut_main_percent: float = 40.0

    def as_dict(self) -> dict[str, Any]:
        """Return the parameters as a plain dict (without the year)."""
        data = asdict(self)
        data.pop("year")
        return data


DEFAULT_TAX_PARAMETERS: dict[int, TaxYearParameters] = {
    2025: TaxYearParameters(
        year=2025,
        home_office_rate=6.0,
        home_office_max_days=210,
        commute_rate_first_20_km=0.30,
        commute_rate_from_21_km=0.38,
        flat_rate_percent=0.03,
        single_trip_percent=0.002,
        single_trip_max_trips=180,
    ),
    2026: TaxYearParameters(
        year=2026,
        home_office_rate=6.0,
        home_office_max_days=210,
        commute_rate_first_20_km=0.38,
        commute_rate_from_21_km=0.38,
        flat_rate_percent=0.03,
        single_trip_percent=0.002,
        single_trip_max_trips=180,
    ),
    # Same rates as 2026 (checked in December 2026)
    2027: TaxYearParameters(
        year=2027,
        home_office_rate=6.0,
        home_office_max_days=210,
        commute_rate_first_20_km=0.38,
        commute_rate_from_21_km=0.38,
        flat_rate_percent=0.03,
        single_trip_percent=0.002,
        single_trip_max_trips=180,
    ),
}

OVERRIDABLE_FIELDS: tuple[str, ...] = (
    "home_office_rate",
    "home_office_max_days",
    "commute_rate_first_20_km",
    "commute_rate_from_21_km",
    "flat_rate_percent",
    "single_trip_percent",
    "single_trip_max_trips",
    "car_months",
    "meal_allowance_partial",
    "meal_allowance_full",
    "meal_min_hours",
    "meal_cut_breakfast_percent",
    "meal_cut_main_percent",
)
_INT_FIELDS = {"home_office_max_days", "single_trip_max_trips", "car_months"}


def default_parameters(year: int) -> TaxYearParameters:
    """Return the built-in parameters for ``year``.

    Years without own defaults use the closest earlier year (or the earliest
    known year for years before that).
    """
    if year in DEFAULT_TAX_PARAMETERS:
        return DEFAULT_TAX_PARAMETERS[year]
    known = sorted(DEFAULT_TAX_PARAMETERS)
    earlier = [y for y in known if y < year]
    base = DEFAULT_TAX_PARAMETERS[earlier[-1] if earlier else known[0]]
    return replace(base, year=year)


def get_tax_parameters(
    year: int, overrides: dict[str, dict[str, Any]] | None = None
) -> TaxYearParameters:
    """Return the parameters for ``year`` with user overrides applied."""
    params = default_parameters(year)
    if not overrides:
        return params
    year_overrides = overrides.get(str(year)) or {}
    changes: dict[str, Any] = {}
    for key in OVERRIDABLE_FIELDS:
        if key in year_overrides and year_overrides[key] is not None:
            value = year_overrides[key]
            changes[key] = int(value) if key in _INT_FIELDS else float(value)
    return replace(params, **changes) if changes else params
