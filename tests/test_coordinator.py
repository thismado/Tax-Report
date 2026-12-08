"""Tests for stamping, corrections, midnight split and day closing."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.arbeitszeit_steuer.const import (
    DOMAIN,
    DayType,
    Location,
    Source,
    conf_actions_end,
    conf_actions_start,
)
from custom_components.arbeitszeit_steuer.models import DayClosingEntry, SessionEntry

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")


def _at(day: int, hour: int, minute: int = 0, month: int = 3) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=TZ)


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: datetime) -> None:
    freezer.move_to(to)
    async_fire_time_changed(hass, to)
    await hass.async_block_till_done()


async def test_start_stop_via_services(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """A session is written when it ends."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    response = await hass.services.async_call(
        DOMAIN, "start", {"ort": "homeoffice"}, blocking=True, return_response=True
    )
    assert response["start"].startswith("2026-03-02T08:00")
    assert coordinator.open_session.location == Location.HOMEOFFICE

    freezer.move_to(_at(2, 12, 0))
    await coordinator.async_refresh()
    assert coordinator.data.today.work.gross_minutes == 240

    await hass.services.async_call(DOMAIN, "stop", {"zeitpunkt": "12:15"}, blocking=True)
    assert coordinator.open_session is None
    sessions = coordinator.ledger.sessions(date(2026, 3, 2))
    assert len(sessions) == 1
    assert sessions[0].end == _at(2, 12, 15)
    assert sessions[0].source == Source.SERVICE
    assert coordinator.data.today.net_minutes == 255


async def test_stop_without_session(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Stopping without a running session is an error."""
    await setup_integration()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "stop", {}, blocking=True)


async def test_stop_before_start_is_rejected(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """The end must not lie before the start."""
    entry = await setup_integration()
    await entry.runtime_data.async_start(Location.HOMEOFFICE)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "stop", {"zeitpunkt": "07:30"}, blocking=True)


async def test_start_far_in_future_is_rejected(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Stamps more than an hour ahead are rejected."""
    await setup_integration()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "start", {"ort": "office", "zeitpunkt": "10:30"}, blocking=True
        )


async def test_location_change_with_previous_end(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """The old session ends at its last event; the gap is a break."""
    entry = await setup_integration(at="2026-03-02T07:10:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE, source=Source.LAPTOP)
    freezer.move_to(_at(2, 9, 35))
    await coordinator.async_start(
        Location.OFFICE, _at(2, 9, 30), Source.ZONE, previous_end=_at(2, 8, 50)
    )
    sessions = coordinator.ledger.sessions(date(2026, 3, 2))
    assert [(s.start, s.end, s.location) for s in sessions] == [
        (_at(2, 7, 10), _at(2, 8, 50), Location.HOMEOFFICE)
    ]
    assert coordinator.open_session.start == _at(2, 9, 30)
    assert coordinator.data.today.day_type == DayType.OFFICE


async def test_same_location_start_is_noop(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Starting the running location again keeps the session."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    first = await coordinator.async_start(Location.OFFICE)
    freezer.move_to(_at(2, 9, 0))
    second = await coordinator.async_start(Location.OFFICE, source=Source.APPLE_HOME)
    assert first.id == second.id
    assert coordinator.ledger.sessions(date(2026, 3, 2)) == []


async def test_midnight_split(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """A session over midnight is split; the open part continues."""
    entry = await setup_integration(at="2026-03-02T22:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    await _tick(hass, freezer, _at(3, 0, 0))
    first = coordinator.ledger.sessions(date(2026, 3, 2))
    assert [(s.start, s.end) for s in first] == [(_at(2, 22), _at(3, 0))]
    assert coordinator.open_session.start == _at(3, 0)
    # the day is not reset while the session runs
    assert coordinator.data.today.day_type == DayType.HOMEOFFICE

    freezer.move_to(_at(3, 2, 0))
    await coordinator.async_stop()
    second = coordinator.ledger.sessions(date(2026, 3, 3))
    assert [(s.start, s.end, s.source) for s in second] == [(_at(3, 0), _at(3, 2), Source.SPLIT)]


async def test_stop_after_missed_midnight(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Without the midnight job the stop still splits correctly."""
    entry = await setup_integration(at="2026-03-02T23:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(3, 1, 0))
    await coordinator.async_stop()
    assert len(coordinator.ledger.sessions(date(2026, 3, 2))) == 1
    assert len(coordinator.ledger.sessions(date(2026, 3, 3))) == 1


async def test_correct_session_keeps_original(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """A correction supersedes the session, the original stays in the journal."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(2, 16, 30))
    (original,) = await coordinator.async_stop()

    response = await hass.services.async_call(
        DOMAIN,
        "correct_session",
        {"sitzung_id": original.id, "start": "07:45", "begruendung": "Laptop zu spät"},
        blocking=True,
        return_response=True,
    )
    (new_id,) = response["eintraege"]
    sessions = coordinator.ledger.sessions(date(2026, 3, 2))
    assert [(s.id, s.start, s.end, s.note) for s in sessions] == [
        (new_id, _at(2, 7, 45), _at(2, 16, 30), "Laptop zu spät")
    ]
    assert coordinator.ledger.get(original.id) is not None
    assert not coordinator.ledger.is_effective(original.id)

    # delete it
    await hass.services.async_call(
        DOMAIN, "correct_session", {"sitzung_id": new_id, "loeschen": True}, blocking=True
    )
    assert coordinator.ledger.sessions(date(2026, 3, 2)) == []


async def test_correct_session_add_and_overlap(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """New sessions need a location and must not overlap."""
    entry = await setup_integration(at="2026-03-03T08:00:00+01:00")
    coordinator = entry.runtime_data
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "correct_session",
            {"datum": "2026-03-02", "start": "08:00", "ende": "12:00"},
            blocking=True,
        )
    await hass.services.async_call(
        DOMAIN,
        "correct_session",
        {"datum": "2026-03-02", "start": "08:00", "ende": "12:00", "ort": "office"},
        blocking=True,
    )
    assert len(coordinator.ledger.sessions(date(2026, 3, 2))) == 1
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "correct_session",
            {"datum": "2026-03-02", "start": "11:00", "ende": "13:00", "ort": "office"},
            blocking=True,
        )
    # night shift: end before start means the next day
    await hass.services.async_call(
        DOMAIN,
        "correct_session",
        {"datum": "2026-03-01", "start": "22:00", "ende": "01:00", "ort": "homeoffice"},
        blocking=True,
    )
    assert len(coordinator.ledger.sessions(date(2026, 3, 1))) == 1
    assert coordinator.ledger.sessions(date(2026, 3, 2))[0].start == _at(2, 0, 0)


async def test_correct_open_session_start(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """The start of the running session can be corrected."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    session = await coordinator.async_start(Location.HOMEOFFICE)
    await hass.services.async_call(
        DOMAIN, "correct_session", {"sitzung_id": session.id, "start": "07:40"}, blocking=True
    )
    assert coordinator.open_session.start == _at(2, 7, 40)
    assert coordinator.open_session.id == session.id


async def test_add_break_rounded_up(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """A manual break is topped up to the full break."""
    entry = await setup_integration(at="2026-03-03T08:00:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_correct_session(
        date(2026, 3, 2), _at(2, 8).time(), _at(2, 16, 30).time(), Location.HOMEOFFICE
    )
    await hass.services.async_call(
        DOMAIN,
        "add_pause",
        {"datum": "2026-03-02", "start": "12:00", "ende": "12:20"},
        blocking=True,
    )
    summary = coordinator.ledger.summarize(date(2026, 3, 2), coordinator.settings.day_settings)
    assert summary.work.manual_break_minutes == 20
    assert summary.net_minutes == 480
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "add_pause", {"datum": "2026-03-02"}, blocking=True)


async def test_set_day_type_and_company_car(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Day type and company car flag can be set retroactively."""
    entry = await setup_integration(at="2026-03-04T08:00:00+01:00")
    coordinator = entry.runtime_data
    await hass.services.async_call(
        DOMAIN, "set_tagestyp", {"datum": "2026-03-02", "typ": "vacation"}, blocking=True
    )
    assert coordinator.ledger.manual_day_type(date(2026, 3, 2)) == DayType.VACATION
    await coordinator.async_correct_session(
        date(2026, 3, 3), _at(3, 8).time(), _at(3, 16).time(), Location.OFFICE
    )
    await hass.services.async_call(
        DOMAIN,
        "set_tagestyp",
        {"datum": "2026-03-03", "dienstwagen_genutzt": "nein"},
        blocking=True,
    )
    assert coordinator.data.tax_current.counts.office_days == 1
    assert coordinator.data.tax_current.counts.company_car_trips == 0
    assert coordinator.data.tax_current.counts.vacation_days == 1
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_tagestyp", {}, blocking=True)


async def test_location_actions(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Start switches on, end switches off; scenes are activated."""
    turn_on = async_mock_service(hass, "homeassistant", "turn_on")
    turn_off = async_mock_service(hass, "homeassistant", "turn_off")
    entry = await setup_integration(
        **{
            conf_actions_start(Location.HOMEOFFICE): ["light.schreibtisch"],
            conf_actions_end(Location.HOMEOFFICE): ["light.schreibtisch", "scene.feierabend"],
        }
    )
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in turn_on] == [["light.schreibtisch"]]
    freezer.move_to(_at(2, 9))
    await coordinator.async_stop()
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in turn_off] == [["light.schreibtisch"]]
    assert turn_on[-1].data["entity_id"] == ["scene.feierabend"]
    # no actions for the office
    await coordinator.async_start(Location.OFFICE)
    await hass.async_block_till_done()
    assert len(turn_on) == 2


async def test_target_reached_at(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Start 08:12, no break: 8 h net are reached at 16:42."""
    entry = await setup_integration(at="2026-03-02T08:12:00+01:00")
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(2, 11, 54))
    await coordinator.async_refresh()
    data = coordinator.data
    assert data.target_minutes == 480
    assert data.target_reached_at == _at(2, 16, 42)
    assert data.target_break_minutes == 30
    assert data.today.work.gross_minutes == 222


async def test_closing_and_reclosing(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """23:55 writes a closing; a later correction writes a new revision."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    await coordinator.async_start(Location.OFFICE)
    freezer.move_to(_at(2, 16, 30))
    (session,) = await coordinator.async_stop()
    await _tick(hass, freezer, _at(2, 23, 55))
    closing = coordinator.ledger.closing(date(2026, 3, 2))
    assert isinstance(closing, DayClosingEntry)
    assert closing.revision == 1
    assert closing.day_type == DayType.OFFICE
    assert closing.net_minutes == 480
    assert closing.target_minutes == 480
    assert closing.scheduled_workday
    assert closing.company_car_used is True

    await _tick(hass, freezer, _at(3, 9, 0))
    await coordinator.async_correct_session(
        None, _at(2, 7, 30).time(), None, None, "früher", session.id
    )
    closing = coordinator.ledger.closing(date(2026, 3, 2))
    assert closing.revision == 2
    assert closing.net_minutes == 510
    assert coordinator.data.saldo_week == 30

    # nothing changed: no new revision
    await coordinator.async_close_day(date(2026, 3, 2))
    assert coordinator.ledger.closing(date(2026, 3, 2)).revision == 2


async def test_catch_up_after_downtime(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Missed closings are written at the next start."""
    entry = await setup_integration()
    coordinator = entry.runtime_data
    assert coordinator.storage.state["last_closed_day"] == "2026-03-01"
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to(_at(5, 8, 0))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    closings = coordinator.ledger.closed_days(date(2026, 3, 1), date(2026, 3, 5))
    assert [c.day for c in closings] == [date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4)]
    # three workdays without work
    assert coordinator.data.saldo_week == -3 * 480
    assert coordinator.storage.state["last_closed_day"] == "2026-03-04"


async def test_open_session_survives_restart(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """The running session is persisted and split after a restart past midnight."""
    entry = await setup_integration(at="2026-03-02T20:00:00+01:00")
    await entry.runtime_data.async_start(Location.HOMEOFFICE)
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to(_at(3, 7, 0))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert coordinator.open_session.start == _at(3, 0, 0)
    sessions = coordinator.ledger.sessions(date(2026, 3, 2))
    assert [(s.start, s.end) for s in sessions] == [(_at(2, 20), _at(3, 0))]
    assert coordinator.data.forgotten is False
    freezer.move_to(_at(3, 10, 0))
    await coordinator.async_refresh()
    # running for 10 h since the original start is not tracked; 20:00 is the limit
    freezer.move_to(_at(3, 20, 1))
    await coordinator.async_refresh()
    assert coordinator.data.forgotten is True


async def test_journal_entries_are_sessions(
    hass: HomeAssistant, setup_integration: SetupIntegration, hass_storage, freezer
) -> None:
    """Sessions end up in the year journal on disk."""
    entry = await setup_integration()
    await entry.runtime_data.async_start(Location.HOMEOFFICE)
    freezer.move_to(_at(2, 9, 0))
    await entry.runtime_data.async_stop()
    await hass.async_block_till_done()
    raw = hass_storage["arbeitszeit_steuer.journal_2026"]["data"]["entries"]
    kinds = [e["kind"] for e in raw]
    assert kinds.count(SessionEntry.KIND) == 1
    assert timedelta(hours=1) == datetime.fromisoformat(raw[-1]["end"]) - datetime.fromisoformat(
        raw[-1]["start"]
    )
