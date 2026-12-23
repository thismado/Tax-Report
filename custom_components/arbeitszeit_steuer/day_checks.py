"""Repairs "Tag prüfen": past days that deserve a second look.

A day of the last 31 days (up to yesterday) gets a repair issue when

* a start, stop or "forgotten" suggestion of the day was never answered
  (expired), unless the evening question of the day was confirmed or the day
  was corrected afterwards, or
* more than 10 hours of net working time were recorded.

The issue offers "Stimmt so" (the day is remembered as checked) and
"Zeiten korrigieren" (replace the sessions of the day).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOCATION_LABELS, Source
from .logic.time_input import format_hours_de
from .models import SuggestionKind, SuggestionStatus

if TYPE_CHECKING:
    from .assistant import SuggestionAssistant
    from .coordinator import ArbeitszeitCoordinator
    from .ledger import DaySummary

_LOGGER = logging.getLogger(__name__)

ISSUE_PREFIX = "check_day_"
CHECK_DAYS = 31
LONG_DAY_MINUTES = 600
STATE_CHECKED = "checked_days"

_UNANSWERED_KINDS = (SuggestionKind.START, SuggestionKind.STOP, SuggestionKind.FORGOTTEN)
# sources of a later look at the day by the user
_REVIEW_SOURCES = (Source.CORRECTION, Source.EVENING, Source.UI, Source.DASHBOARD)


def issue_id(day: date) -> str:
    """Repair issue of ``day``."""
    return f"{ISSUE_PREFIX}{day.isoformat()}"


def issue_day(issue: str) -> date | None:
    """Day of a repair issue id (``None`` for other issues)."""
    if not issue.startswith(ISSUE_PREFIX):
        return None
    try:
        return date.fromisoformat(issue.removeprefix(ISSUE_PREFIX))
    except ValueError:
        return None


@dataclass(frozen=True, slots=True)
class DayFinding:
    """Why a day should be checked."""

    day: date
    suggestions: tuple[str, ...]  # titles of the unanswered suggestions
    long_day: bool

    @property
    def translation_key(self) -> str:
        if self.suggestions and self.long_day:
            return "check_day_both"
        return "check_day_unconfirmed" if self.suggestions else "check_day_long"


def ranges_text(summary: DaySummary) -> str:
    """Sessions of a day as "08:00-12:00, 12:30-16:45"."""
    parts = []
    for span in summary.sessions:
        start = dt_util.as_local(span.start).strftime("%H:%M")
        end = dt_util.as_local(span.end)
        end_text = "24:00" if end.date() > summary.day else end.strftime("%H:%M")
        parts.append(f"{start}-{end_text}")
    return ", ".join(parts)


def sessions_text(summary: DaySummary) -> str:
    """Sessions of a day with locations, for the issue text."""
    parts = []
    for span in summary.sessions:
        start = dt_util.as_local(span.start).strftime("%H:%M")
        end = dt_util.as_local(span.end)
        end_text = "24:00" if end.date() > summary.day else end.strftime("%H:%M")
        parts.append(f"{start}–{end_text} {LOCATION_LABELS.get(span.location, span.location)}")
    return ", ".join(parts) or "–"


class DayChecks:
    """Creates and removes the repair issues of the last days."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: ArbeitszeitCoordinator,
        assistant: SuggestionAssistant,
    ) -> None:
        """Initialise."""
        self.hass = hass
        self.coordinator = coordinator
        self.assistant = assistant
        self._issues: dict[str, tuple[str, dict[str, str]]] = {}

    async def async_setup(self) -> None:
        """Listen to updates and check once."""
        entry = self.coordinator.config_entry
        entry.async_on_unload(self.coordinator.async_add_listener(self.async_update))
        # issues of a previous run (reload) that are no longer current go away
        registry = ir.async_get(self.hass)
        for (domain, issue), _ in list(registry.issues.items()):
            if domain == DOMAIN and issue_day(issue) is not None:
                self._issues[issue] = ("", {})
        self.async_update()

    @property
    def _checked(self) -> list[str]:
        return self.coordinator.storage.state.setdefault(STATE_CHECKED, [])

    def findings(self) -> dict[date, DayFinding]:
        """Days of the last 31 days (without today) that should be checked."""
        coordinator = self.coordinator
        today = coordinator.today()
        first = today - timedelta(days=CHECK_DAYS)
        checked = set(self._checked)
        unanswered: dict[date, list[Any]] = defaultdict(list)
        evening_ok: set[date] = set()
        for suggestion in self.assistant.suggestions():
            if not first <= suggestion.day < today:
                continue
            if (
                suggestion.kind == SuggestionKind.EVENING
                and suggestion.status == SuggestionStatus.CONFIRMED
            ):
                evening_ok.add(suggestion.day)
            elif (
                suggestion.kind in _UNANSWERED_KINDS
                and suggestion.status == SuggestionStatus.EXPIRED
            ):
                unanswered[suggestion.day].append(suggestion)

        settings = coordinator.settings.day_settings
        result: dict[date, DayFinding] = {}
        day = first
        while day < today:
            if day.isoformat() not in checked:
                titles: tuple[str, ...] = ()
                if day in unanswered and day not in evening_ok:
                    latest = max(s.created for s in unanswered[day])
                    reviewed = any(
                        e.source in _REVIEW_SOURCES and e.created > latest
                        for e in coordinator.ledger.entries_for_day(day)
                    )
                    if not reviewed:
                        titles = tuple(
                            self.assistant.plain_title(s)
                            for s in sorted(unanswered[day], key=lambda s: s.proposed_at)
                        )
                summary = coordinator.ledger.summarize(day, settings)
                long_day = summary.net_minutes > LONG_DAY_MINUTES
                if titles or long_day:
                    result[day] = DayFinding(day, titles, long_day)
            day += timedelta(days=1)
        return result

    @callback
    def async_update(self) -> None:
        """Bring the repair issues in line with the findings."""
        if self.coordinator.data is None:
            return
        settings = self.coordinator.settings.day_settings
        wanted: dict[str, tuple[str, dict[str, str]]] = {}
        for day, finding in self.findings().items():
            summary = self.coordinator.ledger.summarize(day, settings)
            wanted[issue_id(day)] = (
                finding.translation_key,
                {
                    "day": day.strftime("%d.%m.%Y"),
                    "sessions": sessions_text(summary),
                    "hours": format_hours_de(summary.net_minutes),
                    "suggestions": "; ".join(finding.suggestions) or "–",
                },
            )
        for issue in set(self._issues) - set(wanted):
            ir.async_delete_issue(self.hass, DOMAIN, issue)
            del self._issues[issue]
        for issue, (key, placeholders) in wanted.items():
            if self._issues.get(issue) == (key, placeholders):
                continue
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue,
                is_fixable=True,
                is_persistent=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=key,
                translation_placeholders=placeholders,
                data={"day": issue.removeprefix(ISSUE_PREFIX)},
            )
            self._issues[issue] = (key, placeholders)

    async def async_mark_checked(self, day: date) -> None:
        """Remember ``day`` as checked ("Stimmt so")."""
        oldest = (self.coordinator.today() - timedelta(days=CHECK_DAYS)).isoformat()
        kept = [d for d in self._checked if d >= oldest and d != day.isoformat()]
        kept.append(day.isoformat())
        self.coordinator.storage.state[STATE_CHECKED] = sorted(kept)
        await self.coordinator.storage.async_save_state()
        self.async_update()


@callback
def async_remove_issues(hass: HomeAssistant) -> None:
    """Delete all repair issues of the integration (on removal)."""
    registry = ir.async_get(hass)
    for domain, issue in list(registry.issues):
        if domain == DOMAIN:
            ir.async_delete_issue(hass, DOMAIN, issue)
