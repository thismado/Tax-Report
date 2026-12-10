"""Working time with statutory breaks.

Rule (as used by the employer's time recording, configurable):

* Work time ``W`` = time in sessions minus breaks entered within sessions.
* Required break ``P``: 30 min if ``W`` > 6:00 h, 45 min if ``W`` > 9:00 h.
* Recorded breaks ``R`` = gaps between sessions + breaks entered manually.
* With rounding up (default) the deduction is ``max(0, P - R)``: a recorded
  break is topped up to the full required break. Without rounding up the full
  break is only deducted when no break was recorded at all.
* Net work time = ``W`` - deduction.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
import itertools

from .split import minutes_between


@dataclass(frozen=True, slots=True)
class BreakRule:
    """Automatic break deduction."""

    enabled: bool = True
    # (work minutes threshold, required break minutes); ``W > threshold``
    tiers: tuple[tuple[int, int], ...] = ((360, 30), (540, 45))
    round_up: bool = True

    def required_break(self, work_minutes: int) -> int:
        """Required break for ``work_minutes`` of work."""
        required = 0
        for threshold, minutes in self.tiers:
            if work_minutes > threshold:
                required = max(required, minutes)
        return required

    def deduction(self, work_minutes: int, recorded_break_minutes: int) -> int:
        """Minutes to deduct automatically."""
        if not self.enabled:
            return 0
        required = self.required_break(work_minutes)
        if self.round_up:
            missing = max(0, required - recorded_break_minutes)
        else:
            missing = required if recorded_break_minutes == 0 else 0
        return min(missing, work_minutes)


@dataclass(frozen=True, slots=True)
class WorkTime:
    """Working time of one day."""

    gross_minutes: int = 0  # time within sessions
    gap_minutes: int = 0  # gaps between sessions
    manual_break_minutes: int = 0  # breaks entered within sessions
    work_minutes: int = 0  # gross - manual breaks
    required_break_minutes: int = 0
    deduction_minutes: int = 0
    net_minutes: int = 0
    sessions: tuple[tuple[datetime, datetime], ...] = field(default=())

    @property
    def recorded_break_minutes(self) -> int:
        """Gaps plus manual breaks."""
        return self.gap_minutes + self.manual_break_minutes

    @property
    def total_break_minutes(self) -> int:
        """Recorded breaks plus automatic deduction."""
        return self.recorded_break_minutes + self.deduction_minutes


def compute_work_time(
    sessions: Sequence[tuple[datetime, datetime]],
    manual_break_minutes: int,
    rule: BreakRule,
) -> WorkTime:
    """Compute the working time of one day from its sessions."""
    ordered = sorted(sessions)
    gross = sum(minutes_between(start, end) for start, end in ordered)
    gaps = 0
    for (_, prev_end), (next_start, _) in itertools.pairwise(ordered):
        gaps += minutes_between(prev_end, next_start)
    manual = max(0, min(manual_break_minutes, gross))
    work = gross - manual
    recorded = gaps + manual
    deduction = rule.deduction(work, recorded)
    return WorkTime(
        gross_minutes=gross,
        gap_minutes=gaps,
        manual_break_minutes=manual,
        work_minutes=work,
        required_break_minutes=rule.required_break(work),
        deduction_minutes=deduction,
        net_minutes=work - deduction,
        sessions=tuple(ordered),
    )


def net_for_work(work_minutes: int, recorded_break_minutes: int, rule: BreakRule) -> int:
    """Net minutes for a given amount of work and recorded breaks."""
    return work_minutes - rule.deduction(work_minutes, recorded_break_minutes)


def work_needed_for_target(
    target_minutes: int, recorded_break_minutes: int, rule: BreakRule
) -> int | None:
    """Smallest amount of work (before deduction) that yields ``target`` net minutes.

    Assumes no further break is taken. ``None`` if the target is not positive.
    """
    if target_minutes <= 0:
        return None
    work = target_minutes
    # Net is monotonic apart from the jumps at the thresholds; step forward.
    for _ in range(24 * 60):
        if net_for_work(work, recorded_break_minutes, rule) >= target_minutes:
            return work
        work += 1
    return None
