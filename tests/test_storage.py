"""Tests for the durable storage."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant

from custom_components.arbeitszeit_steuer.const import Location
from custom_components.arbeitszeit_steuer.models import SessionEntry, VoidEntry
from custom_components.arbeitszeit_steuer.storage import ArbeitszeitStorage

TZ = ZoneInfo("Europe/Berlin")


async def test_append_and_reload(hass: HomeAssistant, hass_storage) -> None:
    """Entries are written per year and loaded again."""
    storage = ArbeitszeitStorage(hass)
    await storage.async_load()
    s1 = SessionEntry(
        day=date(2024, 12, 30),
        start=datetime(2024, 12, 30, 8, tzinfo=TZ),
        end=datetime(2024, 12, 30, 12, tzinfo=TZ),
        location=Location.HOMEOFFICE,
    )
    s2 = SessionEntry(
        day=date(2026, 1, 2),
        start=datetime(2026, 1, 2, 8, tzinfo=TZ),
        end=datetime(2026, 1, 2, 12, tzinfo=TZ),
        location=Location.OFFICE,
    )
    await storage.async_append([s1, s2])
    await storage.async_append([VoidEntry(day=s2.day, target=s2.id)])

    assert "arbeitszeit_steuer.journal_2024" in hass_storage
    assert len(hass_storage["arbeitszeit_steuer.journal_2026"]["data"]["entries"]) == 2
    assert 2024 in hass_storage["arbeitszeit_steuer.state"]["data"]["years"]

    storage2 = ArbeitszeitStorage(hass)
    await storage2.async_load()
    assert 2024 in storage2.years
    ids = {e.id for e in storage2.entries()}
    assert {s1.id, s2.id} <= ids


async def test_state_roundtrip(hass: HomeAssistant, hass_storage) -> None:
    """The state file is saved and loaded."""
    storage = ArbeitszeitStorage(hass)
    await storage.async_load()
    storage.state["last_closed_day"] = "2026-03-01"
    await storage.async_save_state()
    storage2 = ArbeitszeitStorage(hass)
    await storage2.async_load()
    assert storage2.state["last_closed_day"] == "2026-03-01"
    assert storage2.state["suggestions"] == []


async def test_unreadable_entry_is_skipped(hass: HomeAssistant, hass_storage, caplog) -> None:
    """A broken entry is logged and skipped, the rest is loaded."""
    hass_storage["arbeitszeit_steuer.journal_2026"] = {
        "version": 1,
        "minor_version": 1,
        "key": "arbeitszeit_steuer.journal_2026",
        "data": {
            "entries": [
                {"kind": "void", "day": "2026-01-02", "target": "x", "id": "1"},
                {"kind": "bogus", "day": "2026-01-02"},
            ]
        },
    }
    storage = ArbeitszeitStorage(hass)
    await storage.async_load()
    assert [e.id for e in storage.entries([2026])] == ["1"]
    assert "Skipping unreadable journal entry" in caplog.text
