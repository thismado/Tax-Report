"""Typed access to the options of the config entry."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import time
from typing import Any

from .const import (
    CONF_BREAK_AUTO,
    CONF_BREAK_MINUTES_1,
    CONF_BREAK_MINUTES_2,
    CONF_BREAK_ROUND_UP,
    CONF_BREAK_THRESHOLD_1,
    CONF_BREAK_THRESHOLD_2,
    CONF_DAILY_TARGET_HOURS,
    CONF_DASHBOARD_PATH,
    CONF_DISTANCE_KM,
    CONF_EV_FACTOR,
    CONF_FORGOTTEN_HOURS,
    CONF_LIST_PRICE,
    CONF_REMINDER_TIME,
    CONF_TAX_OVERRIDES,
    CONF_TRIP_BREAKFAST,
    CONF_TRIP_REIMBURSEMENT,
    CONF_WORKDAYS,
    DEFAULT_OPTIONS,
    OLD_DEFAULT_DASHBOARD_PATH,
    WEEKDAYS,
    Location,
    conf_actions_end,
    conf_actions_start,
)
from .ledger import DaySettings
from .logic.breaks import BreakRule
from .tax_params import TaxYearParameters, get_tax_parameters


def merged_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """Options with defaults for missing keys."""
    merged = {**DEFAULT_OPTIONS, **options}
    if merged.get(CONF_DASHBOARD_PATH) == OLD_DEFAULT_DASHBOARD_PATH:
        merged[CONF_DASHBOARD_PATH] = DEFAULT_OPTIONS[CONF_DASHBOARD_PATH]
    return merged


def parse_clock(value: Any, fallback: time) -> time:
    """Parse ``HH:MM[:SS]`` from the time selector."""
    if isinstance(value, time):
        return value
    try:
        parts = [int(p) for p in str(value).split(":")]
        return time(parts[0], parts[1] if len(parts) > 1 else 0)
    except (ValueError, IndexError):
        return fallback


def _hours_to_minutes(value: Any, default: float) -> int:
    try:
        return round(float(value) * 60)
    except (TypeError, ValueError):
        return round(default * 60)


def _float(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True, slots=True)
class Settings:
    """Settings derived from the options."""

    options: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Settings:
        """Create from the config entry options."""
        return cls(merged_options(options))

    def get(self, key: str, default: Any = None) -> Any:
        """Raw option value."""
        value = self.options.get(key, default)
        return default if value in (None, "") else value

    @property
    def break_rule(self) -> BreakRule:
        """Automatic break deduction."""
        o = self.options
        return BreakRule(
            enabled=bool(o[CONF_BREAK_AUTO]),
            tiers=(
                (_hours_to_minutes(o[CONF_BREAK_THRESHOLD_1], 6.0), int(o[CONF_BREAK_MINUTES_1])),
                (_hours_to_minutes(o[CONF_BREAK_THRESHOLD_2], 9.0), int(o[CONF_BREAK_MINUTES_2])),
            ),
            round_up=bool(o[CONF_BREAK_ROUND_UP]),
        )

    @property
    def target_minutes(self) -> int:
        """Daily target in minutes."""
        return _hours_to_minutes(self.options[CONF_DAILY_TARGET_HOURS], 8.0)

    @property
    def distance_km(self) -> int:
        """One-way distance to the first place of work (full km)."""
        return int(_float(self.options[CONF_DISTANCE_KM]))

    @property
    def day_settings(self) -> DaySettings:
        """Settings for the evaluation of a day."""
        return DaySettings(
            break_rule=self.break_rule,
            target_minutes=self.target_minutes,
            distance_km=self.distance_km,
        )

    @property
    def workdays(self) -> set[int]:
        """Configured weekdays (0 = Monday)."""
        return {WEEKDAYS.index(d) for d in self.options.get(CONF_WORKDAYS, []) if d in WEEKDAYS}

    @property
    def list_price(self) -> float:
        """Gross list price of the company car."""
        return _float(self.options[CONF_LIST_PRICE])

    @property
    def ev_factor(self) -> float:
        """Factor for electric cars (1, 0.5 or 0.25; stored as "1", "0_5", "0_25")."""
        return _float(str(self.options[CONF_EV_FACTOR]).replace("_", "."), 1.0)

    @property
    def forgotten_minutes(self) -> int:
        """Open session length after which it counts as forgotten."""
        return _hours_to_minutes(self.options[CONF_FORGOTTEN_HOURS], 10.0)

    @property
    def reminder_time(self) -> time:
        """Time of the "still clocked in?" reminder."""
        return parse_clock(self.options[CONF_REMINDER_TIME], time(20, 0))

    @property
    def trip_reimbursement(self) -> str:
        """Tax-free reimbursement of the meal allowances ("full" or "none")."""
        return str(self.options.get(CONF_TRIP_REIMBURSEMENT) or "full")

    @property
    def trip_breakfast_default(self) -> bool:
        """Breakfast is usually provided after an overnight stay."""
        return bool(self.options.get(CONF_TRIP_BREAKFAST, True))

    def tax_parameters(self, year: int) -> TaxYearParameters:
        """Tax parameters of ``year`` with overrides."""
        return get_tax_parameters(year, self.options.get(CONF_TAX_OVERRIDES) or {})

    def start_actions(self, location: Location) -> list[str]:
        """Entities switched on when a session at ``location`` starts."""
        return list(self.options.get(conf_actions_start(location)) or [])

    def end_actions(self, location: Location) -> list[str]:
        """Entities switched off when a session at ``location`` ends."""
        return list(self.options.get(conf_actions_end(location)) or [])
