"""Tests for removing sessions and breaks."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.arbeitszeit_steuer.const import (
    DOMAIN,
    Location,
    Source,
    conf_actions_end,
)
from custom_components.arbeitszeit_steuer.models import (
    DiscardedSessionEntry,
    VoidEntry,
    entry_from_dict,
)

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, day, hour, minute, tzinfo=TZ)


async def test_discard_open_session(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """A wrong stamp is discarded: no working time, end actions run, journal keeps it."""
    turn_off = async_mock_service(hass, "homeassistant", "turn_off")
    async_mock_service(hass, "homeassistant", "turn_on")
    entry = await setup_integration(
        **{conf_actions_end(Location.HOMEOFFICE): ["light.schreibtisch"]}
    )
    coordinator = entry.runtime_data
    session = await coordinator.async_start(Location.HOMEOFFICE, source=Source.APPLE_HOME)
    freezer.move_to(_at(2, 8, 20))
    await hass.services.async_call(
        DOMAIN,
        "correct_session",
        {"sitzung_id": session.id, "loeschen": True, "begruendung": "Fehlstempel"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert coordinator.open_session is None
    assert coordinator.ledger.sessions(date(2026, 3, 2)) == []
    assert coordinator.data.today.net_minutes == 0
    assert [c.data["entity_id"] for c in turn_off] == [["light.schreibtisch"]]
    discarded = [e for e in coordinator.storage.entries() if isinstance(e, DiscardedSessionEntry)]
    assert len(discarded) == 1
    record = discarded[0]
    assert (record.start, record.end, record.location) == (
        _at(2, 8),
        _at(2, 8, 20),
        Location.HOMEOFFICE,
    )
    assert (record.session_id, record.session_source, record.note) == (
        session.id,
        Source.APPLE_HOME,
        "Fehlstempel",
    )
    # round trip through storage
    assert entry_from_dict(record.to_dict()) == record
    # the switch shows "off"
    switch = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{entry.entry_id}_work_active"
    )
    assert hass.states.get(switch).state == "off"


async def test_discard_without_open_session(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Discarding needs a running session."""
    entry = await setup_integration()
    with pytest.raises(ServiceValidationError):
        await entry.runtime_data.async_discard_open()


async def test_delete_break(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """A manual break can be removed again; the day is closed again."""
    entry = await setup_integration(at="2026-03-03T08:00:00+01:00")
    coordinator = entry.runtime_data
    day = date(2026, 3, 2)
    await coordinator.async_correct_session(
        day, _at(2, 8).time(), _at(2, 17).time(), Location.HOMEOFFICE
    )
    response = await hass.services.async_call(
        DOMAIN,
        "add_pause",
        {"datum": "2026-03-02", "dauer": 60},
        blocking=True,
        return_response=True,
    )
    break_id = response["pause_id"]
    assert coordinator.ledger.closing(day).net_minutes == 480

    response = await hass.services.async_call(
        DOMAIN,
        "add_pause",
        {"pause_id": break_id, "loeschen": True, "begruendung": "doppelt"},
        blocking=True,
        return_response=True,
    )
    assert response == {"pause_id": break_id}
    assert coordinator.ledger.breaks(day) == []
    assert coordinator.ledger.get(break_id) is not None
    voids = [e for e in coordinator.storage.entries() if isinstance(e, VoidEntry)]
    assert voids[-1].target == break_id
    assert voids[-1].note == "doppelt"
    # 9 h gross, 30 min statutory break
    assert coordinator.ledger.closing(day).net_minutes == 510

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "add_pause", {"pause_id": break_id, "loeschen": True}, blocking=True
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "add_pause", {"loeschen": True}, blocking=True)
    # a session id is not a break
    (session,) = coordinator.ledger.sessions(day)
    with pytest.raises(ServiceValidationError):
        await coordinator.async_delete_break(session.id)
