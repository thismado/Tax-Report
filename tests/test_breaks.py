"""Tests for the break rule."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from custom_components.arbeitszeit_steuer.logic.breaks import (
    BreakRule,
    compute_work_time,
    work_needed_for_target,
)

TZ = ZoneInfo("Europe/Berlin")
RULE = BreakRule()


def _s(h1: int, m1: int, h2: int, m2: int) -> tuple[datetime, datetime]:
    return (
        datetime(2026, 3, 2, h1, m1, tzinfo=TZ),
        datetime(2026, 3, 2, h2, m2, tzinfo=TZ),
    )


def test_required_break_thresholds() -> None:
    """30 min above 6 h, 45 min above 9 h (strictly greater)."""
    assert RULE.required_break(360) == 0
    assert RULE.required_break(361) == 30
    assert RULE.required_break(540) == 30
    assert RULE.required_break(541) == 45


def test_start_end_only_deducts_full_break() -> None:
    """8:00-16:30 without break: 8:30 h -> 30 min deducted -> 8:00 h net."""
    wt = compute_work_time([_s(8, 0, 16, 30)], 0, RULE)
    assert wt.gross_minutes == 510
    assert wt.deduction_minutes == 30
    assert wt.net_minutes == 480


def test_long_day_deducts_45() -> None:
    """7:00-17:00 without break: 10 h -> 45 min."""
    wt = compute_work_time([_s(7, 0, 17, 0)], 0, RULE)
    assert wt.deduction_minutes == 45
    assert wt.net_minutes == 555


def test_short_day_no_deduction() -> None:
    """Up to 6 h nothing is deducted."""
    wt = compute_work_time([_s(8, 0, 14, 0)], 0, RULE)
    assert wt.deduction_minutes == 0
    assert wt.net_minutes == 360


def test_manual_break_is_rounded_up() -> None:
    """A 15 min manual break is topped up to the full 30 min."""
    wt = compute_work_time([_s(8, 0, 16, 45)], 15, RULE)
    # work = 525 - 15 = 510 > 360 -> required 30, recorded 15 -> deduct 15
    assert wt.manual_break_minutes == 15
    assert wt.work_minutes == 510
    assert wt.deduction_minutes == 15
    assert wt.net_minutes == 495
    assert wt.total_break_minutes == 30


def test_gap_counts_as_break() -> None:
    """A gap between sessions (e.g. commute) counts as recorded break."""
    wt = compute_work_time([_s(8, 0, 12, 0), _s(12, 40, 17, 0)], 0, RULE)
    assert wt.gap_minutes == 40
    assert wt.deduction_minutes == 0
    assert wt.net_minutes == 500


def test_small_gap_topped_up() -> None:
    """A 10 min gap is topped up to 30 min."""
    wt = compute_work_time([_s(8, 0, 12, 0), _s(12, 10, 17, 0)], 0, RULE)
    assert wt.gap_minutes == 10
    assert wt.deduction_minutes == 20
    assert wt.net_minutes == 510


def test_without_round_up() -> None:
    """Without rounding up only days without any break get the deduction."""
    rule = BreakRule(round_up=False)
    assert compute_work_time([_s(8, 0, 16, 45)], 15, rule).deduction_minutes == 0
    assert compute_work_time([_s(8, 0, 16, 45)], 0, rule).deduction_minutes == 30


def test_disabled() -> None:
    """Automatic deduction can be switched off."""
    wt = compute_work_time([_s(7, 0, 17, 0)], 0, BreakRule(enabled=False))
    assert wt.deduction_minutes == 0
    assert wt.net_minutes == 600


def test_manual_break_larger_than_gross() -> None:
    """A manual break cannot exceed the time worked."""
    wt = compute_work_time([_s(8, 0, 8, 20)], 60, RULE)
    assert wt.manual_break_minutes == 20
    assert wt.net_minutes == 0


def test_no_sessions() -> None:
    """No sessions, no work."""
    wt = compute_work_time([], 0, RULE)
    assert wt.net_minutes == 0


def test_deduction_never_makes_net_drop_below_threshold_jump() -> None:
    """Right above 6 h the deduction applies (as in the employer's rule)."""
    # 6:01 h of work -> 30 min deducted -> 5:31 h
    wt = compute_work_time([_s(8, 0, 14, 1)], 0, RULE)
    assert wt.net_minutes == 331


def test_work_needed_for_target() -> None:
    """8 h net need 8:30 h presence without break."""
    assert work_needed_for_target(480, 0, RULE) == 510
    # with 30 min recorded break: 8:00 h of work
    assert work_needed_for_target(480, 30, RULE) == 480
    # with 10 min break: 8:20 h of work
    assert work_needed_for_target(480, 10, RULE) == 500
    # a 5 h target needs no break
    assert work_needed_for_target(300, 0, RULE) == 300
    assert work_needed_for_target(0, 0, RULE) is None
