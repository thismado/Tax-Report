"""Durable storage, independent of the recorder.

* One journal file per calendar year (``.storage/arbeitszeit_steuer.journal_<year>``)
  with an append-only list of entries.
* One state file (``.storage/arbeitszeit_steuer.state``) with the open
  session, open suggestions, suppressions and bookkeeping.

``Store`` writes atomically in the executor; every journal append is saved
immediately so that a crash cannot lose a stamp.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
import copy
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import STORAGE_KEY_JOURNAL_PREFIX, STORAGE_KEY_STATE, STORAGE_VERSION
from .models import JournalEntry, entry_from_dict

_LOGGER = logging.getLogger(__name__)

EMPTY_STATE: dict[str, Any] = {
    "years": [],
    "open_session": None,
    "suggestions": [],
    # {"<detector>": {"ignored": "<date>", "finished": "<date>"}}
    "suppressions": {},
    "last_closed_day": None,
    "notified": {},
    # set once the dashboard was created (never created again automatically)
    "dashboard_created": False,
    # version of the cards module the user was asked to reload the page for
    "cards_version": None,
    # Excel imports, newest last: ids of the written and replaced entries (undo)
    "imports": [],
    # assignments made by the user: header → role, label → location
    "import_assignments": {"columns": {}, "locations": {}},
    # options the closed days were last checked for holidays with (part → value)
    "holiday_sources": None,
}


class ArbeitszeitStorage:
    """Journal per year plus a state file."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialise the storage (call ``async_load`` before use)."""
        self._hass = hass
        # The integration allows a single config entry; the key is global.
        self._state_store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY_STATE)
        self._journal_stores: dict[int, Store[dict[str, Any]]] = {}
        self._journals: dict[int, list[JournalEntry]] = {}
        self._lock = asyncio.Lock()
        self.state: dict[str, Any] = {}

    def _journal_store(self, year: int) -> Store[dict[str, Any]]:
        if year not in self._journal_stores:
            self._journal_stores[year] = Store(
                self._hass, STORAGE_VERSION, f"{STORAGE_KEY_JOURNAL_PREFIX}{year}"
            )
        return self._journal_stores[year]

    @property
    def years(self) -> list[int]:
        """Years with a loaded journal."""
        return sorted(self._journals)

    async def async_load(self) -> None:
        """Load the state and all known journals."""
        stored = await self._state_store.async_load()
        self.state = {**copy.deepcopy(EMPTY_STATE), **(stored or {})}
        today = dt_util.now().date()
        years = set(self.state.get("years") or []) | {today.year - 1, today.year}
        for year in sorted(years):
            await self._async_load_year(year)

    async def _async_load_year(self, year: int) -> None:
        data = await self._journal_store(year).async_load()
        entries: list[JournalEntry] = []
        for raw in (data or {}).get("entries", []):
            try:
                entries.append(entry_from_dict(raw))
            except (ValueError, TypeError, KeyError) as err:
                # Never drop data silently: keep a log line with the raw entry.
                _LOGGER.error("Skipping unreadable journal entry %s: %s", raw, err)
        self._journals[year] = entries

    def entries(self, years: Iterable[int] | None = None) -> list[JournalEntry]:
        """Return all loaded entries (optionally of some years)."""
        selected = self.years if years is None else [y for y in years if y in self._journals]
        result: list[JournalEntry] = []
        for year in selected:
            result.extend(self._journals[year])
        return result

    async def async_append(self, entries: Iterable[JournalEntry]) -> None:
        """Append entries to the journal of their day's year and save at once."""
        by_year: dict[int, list[JournalEntry]] = {}
        for entry in entries:
            by_year.setdefault(entry.day.year, []).append(entry)
        if not by_year:
            return
        async with self._lock:
            new_year = False
            for year, items in by_year.items():
                if year not in self._journals:
                    await self._async_load_year(year)
                self._journals[year].extend(items)
                await self._journal_store(year).async_save(
                    {"entries": [item.to_dict() for item in self._journals[year]]}
                )
                if year not in self.state["years"]:
                    self.state["years"] = sorted({*self.state["years"], year})
                    new_year = True
            if new_year:
                await self._state_store.async_save(self.state)

    async def async_save_state(self) -> None:
        """Save the state file."""
        async with self._lock:
            await self._state_store.async_save(self.state)
