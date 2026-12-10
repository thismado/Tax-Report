"""Tests for (de)serialisation of journal entries."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.arbeitszeit_steuer.const import DayType, Location, Source
from custom_components.arbeitszeit_steuer.models import (
    BreakEntry,
    CarEvent,
    CarEventEntry,
    DayClosingEntry,
    DayFlagEntry,
    DayTypeEntry,
    OdometerEntry,
    OpenSession,
    SessionEntry,
    Suggestion,
    SuggestionKind,
    VoidEntry,
    entry_from_dict,
)

TZ = ZoneInfo("Europe/Berlin")
DAY = date(2026, 3, 2)
AT = datetime(2026, 3, 2, 8, 5, tzinfo=TZ)


@pytest.mark.parametrize(
    "entry",
    [
        SessionEntry(
            day=DAY,
            start=AT,
            end=AT.replace(hour=17),
            location=Location.OFFICE,
            source=Source.ZONE,
            source_end=Source.APPLE_HOME,
            note="x",
        ),
        VoidEntry(day=DAY, target="abc", source=Source.CORRECTION),
        BreakEntry(day=DAY, minutes=30, start=AT, end=AT.replace(minute=35)),
        DayTypeEntry(day=DAY, day_type=DayType.VACATION, source=Source.CALENDAR),
        DayTypeEntry(day=DAY, day_type=None, holiday="Ostermontag"),
        DayFlagEntry(day=DAY, company_car_used=False),
        CarEventEntry(day=DAY, event=CarEvent.ARRIVE, at=AT),
        OdometerEntry(day=DAY, at=AT, value_km=12345.6),
        DayClosingEntry(
            day=DAY,
            revision=2,
            day_type=DayType.OFFICE,
            net_minutes=480,
            target_minutes=480,
            car_arrival=AT,
            company_car_used=True,
        ),
    ],
)
def test_roundtrip(entry) -> None:
    """Entries survive to_dict/from_dict unchanged."""
    data = entry.to_dict()
    assert data["kind"] == entry.KIND
    restored = entry_from_dict(data)
    assert restored == entry
    assert type(restored) is type(entry)


def test_unknown_kind() -> None:
    """Unknown kinds raise."""
    with pytest.raises(ValueError):
        entry_from_dict({"kind": "unknown", "day": "2026-03-02"})


def test_unknown_fields_are_ignored() -> None:
    """Fields written by a newer version are ignored."""
    data = VoidEntry(day=DAY, target="abc").to_dict()
    data["future_field"] = 1
    assert entry_from_dict(data).target == "abc"


def test_runtime_objects_roundtrip() -> None:
    """Open session and suggestion survive (de)serialisation."""
    open_session = OpenSession(start=AT, location=Location.HOMEOFFICE, source=Source.LAPTOP)
    assert OpenSession.from_dict(open_session.to_dict()) == open_session
    suggestion = Suggestion(
        kind=SuggestionKind.START,
        day=DAY,
        detector=Source.LAPTOP,
        proposed_at=AT,
        location=Location.HOMEOFFICE,
    )
    restored = Suggestion.from_dict(suggestion.to_dict())
    assert restored == suggestion
    assert len(restored.short_id) == 8
