"""Tests for the repairs "Tag prüfen"."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.arbeitszeit_steuer.const import DOMAIN, Location, Source
from custom_components.arbeitszeit_steuer.models import (
    Suggestion,
    SuggestionKind,
    SuggestionStatus,
)

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")
DAY = date(2026, 3, 2)
ISSUE = "check_day_2026-03-02"


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, day, hour, minute, tzinfo=TZ)


async def _move(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: datetime) -> None:
    freezer.move_to(to)
    async_fire_time_changed(hass, to)
    await hass.async_block_till_done()


def _issue(hass: HomeAssistant, issue_id: str = ISSUE) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, issue_id)


def _own_issues(hass: HomeAssistant) -> list[str]:
    return sorted(
        i for d, i in ir.async_get(hass).issues if d == DOMAIN and i.startswith("check_day_")
    )


async def _unanswered_start(hass: HomeAssistant, freezer: FrozenDateTimeFactory, coordinator):
    """A start suggestion of 2 March that nobody answers (expires at midnight)."""
    await coordinator.assistant.async_suggest(
        SuggestionKind.START,
        Source.LAPTOP,
        _at(2, 8, 12),
        Location.HOMEOFFICE,
        event="laptop_online",
    )
    await _move(hass, freezer, _at(3, 0, 0) + timedelta(seconds=10))


async def test_unanswered_suggestion_and_confirm(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Unanswered suggestion → issue; "Stimmt so" removes it for good."""
    assert await async_setup_component(hass, "repairs", {})
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00")
    coordinator = entry.runtime_data
    await _unanswered_start(hass, freezer, coordinator)
    issue = _issue(hass)
    assert issue is not None
    assert issue.is_fixable and not issue.is_persistent
    assert issue.translation_key == "check_day_unconfirmed"
    assert issue.translation_placeholders == {
        "day": "02.03.2026",
        "sessions": "–",
        "hours": "0,0 h",
        "suggestions": "Homeoffice ab 08:12?",
    }

    manager = repairs_flow_manager(hass)
    result = await manager.async_init(DOMAIN, context={"issue_id": ISSUE})
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["confirm", "correct"]
    assert result["description_placeholders"]["suggestions"] == "Homeoffice ab 08:12?"
    result = await manager.async_configure(result["flow_id"], {"next_step_id": "confirm"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert _issue(hass) is None
    assert coordinator.storage.state["checked_days"] == ["2026-03-02"]

    # stays checked after a reload
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _own_issues(hass) == []


async def test_issue_names_the_suggestion_not_its_notification(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """A reminder does not change the text of the issue."""
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00")
    assistant = entry.runtime_data.assistant
    suggestion = await assistant.async_suggest(
        SuggestionKind.START, Source.LAPTOP, _at(2, 8, 12), Location.HOMEOFFICE
    )
    await _move(hass, freezer, _at(2, 9, 0))
    assert assistant.describe(assistant.get(suggestion.id)) == "Erinnerung: Homeoffice ab 08:12?"
    await _move(hass, freezer, _at(3, 0, 0) + timedelta(seconds=10))
    assert _issue(hass).translation_placeholders["suggestions"] == "Homeoffice ab 08:12?"


async def test_long_day_and_correct_times(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """More than 10 h → issue; "Zeiten korrigieren" replaces the sessions."""
    assert await async_setup_component(hass, "repairs", {})
    entry = await setup_integration(at="2026-03-03T09:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_correct_session(DAY, time(7, 0), time(18, 30), Location.OFFICE)
    # a long day today is not checked yet
    await coordinator.async_correct_session(
        date(2026, 3, 3), time(5, 0), time(8, 50), Location.OFFICE
    )
    await hass.async_block_till_done()
    issue = _issue(hass)
    assert issue.translation_key == "check_day_long"
    assert issue.translation_placeholders["sessions"] == "07:00–18:30 Büro"
    assert issue.translation_placeholders["hours"] == "10,8 h"
    assert _own_issues(hass) == [ISSUE]

    manager = repairs_flow_manager(hass)
    result = await manager.async_init(DOMAIN, context={"issue_id": ISSUE})
    result = await manager.async_configure(result["flow_id"], {"next_step_id": "correct"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "correct"
    schema = result["data_schema"].schema
    defaults = {str(k): k.default() for k in schema if str(k) in ("ranges", "location")}
    assert defaults == {"ranges": "07:00-18:30", "location": "office"}

    result = await manager.async_configure(
        result["flow_id"], {"ranges": "12:00-8:00", "location": "office"}
    )
    assert result["errors"] == {"ranges": "invalid_ranges"}
    result = await manager.async_configure(
        result["flow_id"],
        {"ranges": "7:00-12:00, 12:30-16:45", "location": "office", "reason": "vergessen"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    sessions = coordinator.ledger.sessions(DAY)
    assert [(s.start, s.end, s.note) for s in sessions] == [
        (_at(2, 7), _at(2, 12), "vergessen"),
        (_at(2, 12, 30), _at(2, 16, 45), "vergessen"),
    ]
    assert _issue(hass) is None


async def test_correction_failed(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """An error of the correction is shown in the form."""
    assert await async_setup_component(hass, "repairs", {})
    entry = await setup_integration(at="2026-03-03T09:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_correct_session(DAY, time(7, 0), time(18, 30), Location.OFFICE)
    await hass.async_block_till_done()
    manager = repairs_flow_manager(hass)
    result = await manager.async_init(DOMAIN, context={"issue_id": ISSUE})
    result = await manager.async_configure(result["flow_id"], {"next_step_id": "correct"})
    with patch.object(
        coordinator, "async_replace_day", side_effect=ServiceValidationError("kaputt")
    ):
        result = await manager.async_configure(
            result["flow_id"], {"ranges": "7:00-12:00", "location": "office"}
        )
    assert result["errors"] == {"base": "correction_failed"}
    assert result["description_placeholders"]["error"] == "kaputt"
    assert _issue(hass) is not None


async def test_reviewed_days_and_both(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Evening "Stimmt" or a later correction counts as checked; both reasons combine."""
    assert await async_setup_component(hass, "repairs", {})
    entry = await setup_integration(at="2026-03-02T08:00:00+01:00")
    coordinator = entry.runtime_data
    await _unanswered_start(hass, freezer, coordinator)
    assert _issue(hass).translation_key == "check_day_unconfirmed"

    # a long day too
    await coordinator.async_correct_session(DAY, time(7, 0), time(18, 30), Location.OFFICE)
    await hass.async_block_till_done()
    # the correction after the suggestion counts as review: only the long day is left
    assert _issue(hass).translation_key == "check_day_long"

    # an evening question confirmed for the day removes the unanswered reason
    await coordinator.assistant.async_suggest(
        SuggestionKind.START, Source.LAPTOP, _at(3, 8, 0), Location.HOMEOFFICE
    )
    evening = Suggestion(
        kind=SuggestionKind.EVENING,
        day=date(2026, 3, 3),
        detector=Source.EVENING,
        proposed_at=_at(3, 18, 30),
        status=SuggestionStatus.CONFIRMED,
    )
    coordinator.storage.state["suggestions"].append(evening.to_dict())
    await _move(hass, freezer, _at(4, 0, 0) + timedelta(seconds=10))
    assert _issue(hass, "check_day_2026-03-03") is None

    # without the evening answer, both reasons on one day
    freezer.move_to(_at(4, 19))
    await coordinator.assistant.async_suggest(
        SuggestionKind.START, Source.LAPTOP, _at(4, 8, 0), Location.HOMEOFFICE
    )
    await coordinator.async_correct_session(
        date(2026, 3, 4), time(6, 0), time(18, 0), Location.HOMEOFFICE
    )
    await coordinator.assistant.async_suggest(
        SuggestionKind.STOP, Source.LAPTOP, _at(4, 18, 0), Location.HOMEOFFICE
    )
    await _move(hass, freezer, _at(5, 0, 0) + timedelta(seconds=10))
    issue = _issue(hass, "check_day_2026-03-04")
    assert issue.translation_key == "check_day_both"
    assert issue.translation_placeholders["suggestions"].count("?") == 2

    # older than 31 days: gone
    await _move(hass, freezer, _at(5, 12) + timedelta(days=32))
    assert _own_issues(hass) == []


async def test_issues_removed_with_the_entry(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Removing the integration removes its issues."""
    assert await async_setup_component(hass, "repairs", {})
    entry = await setup_integration(at="2026-03-03T09:00:00+01:00")
    await entry.runtime_data.async_correct_session(DAY, time(7, 0), time(18, 30), Location.OFFICE)
    await hass.async_block_till_done()
    assert _own_issues(hass) == [ISSUE]
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _own_issues(hass) == []
