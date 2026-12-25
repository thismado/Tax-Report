"""Tests for the Excel import: upload, preview, import and undo."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from datetime import date, datetime, time, timedelta
from io import BytesIO
import json
import os
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.arbeitszeit_steuer.const import DOMAIN, DayType, Location, Source
from custom_components.arbeitszeit_steuer.excel_import import MAX_UPLOADS

from .conftest import SetupIntegration
from .xlsx_files import stamp_list, write_xlsx

type Command = Callable[..., Coroutine[Any, Any, dict[str, Any]]]
type Upload = Callable[..., Coroutine[Any, Any, dict[str, Any]]]

ROWS = [
    ["Datum", "Beginn", "Ende", "Pause", "Ort", "Notiz"],
    [date(2026, 2, 2), time(8, 0), time(16, 30), 45, "Büro", "Teamtag"],
    [date(2026, 2, 3), time(9, 0), time(17, 0), None, "Homeoffice", None],
    [date(2026, 2, 4), time(22, 0), time(1, 0), None, "Homeoffice", None],
]


@pytest.fixture
async def coordinator(setup_integration: SetupIntegration):
    """The integration on Monday, 2 March 2026."""
    entry = await setup_integration()
    return entry.runtime_data


@pytest.fixture
async def command(hass: HomeAssistant, coordinator, hass_ws_client) -> Command:
    """Send a WebSocket command; returns the result or the error.

    The coordinator comes first: the access token is issued at the frozen time.
    """
    client = await hass_ws_client(hass)

    async def _send(command: str, **data: Any) -> dict[str, Any]:
        await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", **data})
        msg = await client.receive_json()
        return msg["result"] if msg["success"] else msg["error"]

    return _send


@pytest.fixture
def upload(
    command: Command,
    hass_client,
    tmp_path: Path,
) -> Upload:
    """Upload tables like the card does and return the preview."""

    async def _upload(*tables: list[list[Any]], content: bytes | None = None) -> dict[str, Any]:
        path = write_xlsx(tmp_path / "zeiten.xlsx", {f"T{i}": t for i, t in enumerate(tables)})
        client = await hass_client()
        response = await client.post(
            "/api/file_upload", data={"file": BytesIO(content or path.read_bytes())}
        )
        assert response.status == 200
        file_id = (await response.json())["file_id"]
        return await command("import_open", file_id=file_id, name="Zeiten 2026.xlsx")

    return _upload


def _sessions(coordinator, day: date) -> list[str]:
    return [
        f"{dt_util.as_local(s.start):%H:%M}-{dt_util.as_local(s.end):%H:%M} {s.location.value}"
        for s in coordinator.ledger.sessions(day)
    ]


def _status(result: dict[str, Any]) -> dict[str, str]:
    return {d["date"][5:]: d["status"] for d in result["days"]}


async def test_stamp_list(coordinator, command: Command, upload: Upload) -> None:
    """A list of stamps: preview, import, second import changes nothing."""
    result = await upload(stamp_list())
    assert result["name"] == "Zeiten 2026.xlsx"
    assert (result["events"], result["header_row"], result["missing"]) == (True, 2, [])
    assert [(c["header"], c["role"]) for c in result["columns"]] == [
        ("Kommend/Gehend", "kind"),
        ("Datum und Zeit", "date"),
        ("Ort", "location"),
        ("Soll", None),
        ("Ist", None),
    ]
    assert result["columns"][1]["example"] == "12.01.2026 08:12"
    assert result["labels"] == [
        {"label": "Homeoffice", "count": 3, "location": "homeoffice"},
        {"label": "Auswärts", "count": 1, "location": "business_trip"},
        {"label": "Büro", "count": 1, "location": "office"},
    ]
    assert _status(result) == {"01-12": "new", "01-13": "new", "01-14": "new", "01-15": "new"}
    assert result["issues"] == [
        {"code": "missing_end", "row": 11, "date": "2026-01-15", "text": "08:41"}
    ]
    assert [d["date"] for d in result["days"] if d["trip_missing"]] == ["2026-01-13"]
    # the preview writes nothing
    assert not coordinator.ledger.sessions(date(2026, 1, 12))

    applied = await command("import_apply", upload_id=result["upload_id"])
    assert (applied["import"]["days"], applied["import"]["sessions"]) == (4, 5)
    assert _sessions(coordinator, date(2026, 1, 12)) == ["08:12-16:48 homeoffice"]
    assert _sessions(coordinator, date(2026, 1, 13)) == ["06:30-17:40 business_trip"]
    assert _sessions(coordinator, date(2026, 1, 14)) == [
        "09:05-11:50 office",
        "13:20-17:10 homeoffice",
    ]
    assert _sessions(coordinator, date(2026, 1, 15)) == ["13:02-18:33 homeoffice"]
    session = coordinator.ledger.sessions(date(2026, 1, 12))[0]
    assert (session.source, session.note) == (Source.IMPORT, "Import Zeile 3")
    # net time by the integration's own rule: 8:36 h gross, 30 min break
    closing = coordinator.ledger.closing(date(2026, 1, 12))
    assert (closing.net_minutes, closing.day_type) == (486, DayType.HOMEOFFICE)

    result = await command("import_preview", upload_id=result["upload_id"])
    assert set(_status(result).values()) == {"existing"}
    assert (await command("import_apply", upload_id=result["upload_id"]))["import"] is None
    assert len((await command("import_list"))["imports"]) == 1


async def test_frontend_fixture(coordinator, command: Command, upload: Upload) -> None:
    """The browser test uses real previews (``UPDATE_FIXTURES=1`` writes them)."""
    await coordinator.async_correct_session(
        date(2026, 1, 12), time(9, 0), time(17, 0), Location.HOMEOFFICE
    )
    fixture: dict[str, Any] = {"open": await upload(stamp_list())}
    upload_id = fixture["open"]["upload_id"]
    applied = await command("import_apply", upload_id=upload_id, replace=["2026-01-12"])
    fixture["apply"] = applied
    fixture["after"] = await command("import_preview", upload_id=upload_id)
    fixture["list"] = await command("import_list")
    unknown = [["Wann", "Los", "Fertig", "Wo"], [date(2026, 2, 2), time(8), time(12), "Halle 3"]]
    fixture["unknown"] = await upload([["Deckblatt"]], unknown)
    fixture["unknown_sheet"] = await command(
        "import_preview", upload_id=fixture["unknown"]["upload_id"], sheet=1
    )
    text = json.dumps(fixture, ensure_ascii=False, indent=1)
    ids = {
        upload_id: "upload1",
        fixture["unknown"]["upload_id"]: "upload2",
        applied["import"]["id"]: "import1",
    }
    for old, new in ids.items():
        text = text.replace(old, new)
    path = Path(__file__).parent / "frontend" / "import.json"
    if os.environ.get("UPDATE_FIXTURES"):
        path.write_text(text + "\n", encoding="utf-8")
    assert text + "\n" == path.read_text(encoding="utf-8"), "run with UPDATE_FIXTURES=1"


async def test_session_rows_with_breaks(coordinator, command: Command, upload: Upload) -> None:
    """Breaks, notes and sessions across midnight."""
    result = await upload(ROWS)
    assert not result["events"]
    assert result["days"][0]["sessions"] == [
        {"start": "08:00", "end": "16:30", "location": "office", "break": 45, "new": True, "row": 2}
    ]
    assert [(d["date"], d["sessions"][0]["end"]) for d in result["days"][2:]] == [
        ("2026-02-04", "24:00"),
        ("2026-02-05", "01:00"),
    ]
    await command("import_apply", upload_id=result["upload_id"])
    day = date(2026, 2, 2)
    assert coordinator.ledger.sessions(day)[0].note == "Teamtag"
    assert [b.minutes for b in coordinator.ledger.breaks(day)] == [45]
    assert coordinator.ledger.closing(day).net_minutes == 465
    assert _sessions(coordinator, date(2026, 2, 5)) == ["00:00-01:00 homeoffice"]


async def test_conflicts(coordinator, command: Command, upload: Upload) -> None:
    """Existing times stay unless the user replaces the day; undo restores them."""
    second, third = date(2026, 2, 2), date(2026, 2, 3)
    await coordinator.async_correct_session(second, time(8, 5), time(12, 0), Location.OFFICE)
    await coordinator.async_correct_session(second, time(18, 0), time(19, 0), Location.HOMEOFFICE)
    await coordinator.async_add_break(second, minutes=10)
    # same times, other location
    await coordinator.async_correct_session(third, time(9, 0), time(17, 0), Location.OFFICE)
    result = await upload(ROWS)
    assert _status(result) == {
        "02-02": "conflict",
        "02-03": "conflict",
        "02-04": "new",
        "02-05": "new",
    }
    assert [s["start"] for s in result["days"][0]["existing"]] == ["08:05", "18:00"]

    applied = await command("import_apply", upload_id=result["upload_id"], replace=["2026-02-02"])
    first = applied["import"]
    assert (first["days"], first["sessions"], first["replaced"]) == (3, 3, 2)
    assert _sessions(coordinator, second) == ["08:00-16:30 office"]
    assert [b.minutes for b in coordinator.ledger.breaks(second)] == [45]
    assert _sessions(coordinator, third) == ["09:00-17:00 office"]

    undone = await command("import_undo", import_id=first["id"])
    assert (undone["removed"], undone["restored"], undone["changed"]) == (3, 2, 0)
    assert _sessions(coordinator, second) == ["08:05-12:00 office", "18:00-19:00 homeoffice"]
    assert [b.minutes for b in coordinator.ledger.breaks(second)] == [10]
    assert not coordinator.ledger.sessions(date(2026, 2, 4))
    assert (await command("import_undo", import_id=first["id"]))["code"] == "unknown_import"
    assert (await command("import_list"))["imports"][0]["undone"]


async def test_undo_leaves_no_missed_workdays(
    coordinator, command: Command, upload: Upload
) -> None:
    """Days before the installation have no balance after the undo."""
    result = await upload(ROWS)
    record = (await command("import_apply", upload_id=result["upload_id"]))["import"]
    assert coordinator.ledger.closed_saldo(date(2026, 2, 1), date(2026, 2, 28)) != 0
    await command("import_undo", import_id=record["id"])
    assert coordinator.ledger.closed_saldo(date(2026, 2, 1), date(2026, 2, 28)) == 0
    assert coordinator.ledger.closing(date(2026, 2, 2)) is None
    # and the same after a restart
    await coordinator.config_entry.runtime_data.storage.async_load()
    entry = coordinator.config_entry
    assert await coordinator.hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.ledger.closing(date(2026, 2, 2)) is None
    assert not entry.runtime_data.ledger.sessions(date(2026, 2, 2))
    # the file can be imported again
    result = await command("import_preview", upload_id=result["upload_id"])
    assert set(_status(result).values()) == {"new"}


async def test_undo_keeps_later_changes(coordinator, command: Command, upload: Upload) -> None:
    """Sessions corrected after the import stay; blocked originals are reported."""
    second = date(2026, 2, 2)
    await coordinator.async_correct_session(second, time(8, 5), time(12, 0), Location.OFFICE)
    result = await upload(ROWS)
    record = (await command("import_apply", upload_id=result["upload_id"], replace=["2026-02-02"]))[
        "import"
    ]
    session = coordinator.ledger.sessions(second)[0]
    await coordinator.async_correct_session(None, end=time(15, 0), session_id=session.id)
    undone = await command("import_undo", import_id=record["id"])
    assert (undone["changed"], undone["restored"], undone["blocked"]) == (1, 0, 1)
    assert _sessions(coordinator, second) == ["08:00-15:00 office"]
    assert coordinator.ledger.closing(second) is not None


async def test_undo_in_a_chain(coordinator, command: Command, upload: Upload) -> None:
    """An import that replaced another one: both can be taken back in turn."""
    day = date(2026, 2, 3)
    one = await upload([ROWS[0], ROWS[2]])
    first = (await command("import_apply", upload_id=one["upload_id"]))["import"]
    changed = [ROWS[0], [day, time(9, 30), time(17, 0), None, "Homeoffice", None]]
    two = await upload(changed)
    second = (await command("import_apply", upload_id=two["upload_id"], replace=[day.isoformat()]))[
        "import"
    ]
    assert _sessions(coordinator, day) == ["09:30-17:00 homeoffice"]
    await command("import_undo", import_id=second["id"])
    assert _sessions(coordinator, day) == ["09:00-17:00 homeoffice"]
    undone = await command("import_undo", import_id=first["id"])
    assert (undone["removed"], undone["changed"]) == (1, 0)
    assert _sessions(coordinator, day) == []
    assert coordinator.ledger.closing(day) is None


async def test_running_session_and_future(coordinator, command: Command, upload: Upload) -> None:
    """The running session is never touched; future times are left out."""
    await coordinator.async_start(Location.OFFICE)
    today, tomorrow = date(2026, 3, 2), date(2026, 3, 3)
    result = await upload(
        [
            ROWS[0],
            [today, time(6, 0), time(7, 0), None, "Homeoffice", None],
            [tomorrow, time(8, 0), time(16, 0), None, "Homeoffice", None],
        ]
    )
    assert (_status(result), result["future"]) == ({"03-02": "new"}, 1)
    coordinator.storage.state["open_session"]["start"] = "2026-03-02T06:30:00+01:00"
    result = await command("import_preview", upload_id=result["upload_id"])
    assert _status(result) == {"03-02": "running"}
    applied = await command(
        "import_apply", upload_id=result["upload_id"], replace=[today.isoformat()]
    )
    assert applied["import"] is None


async def test_assignments_are_remembered(coordinator, command: Command, upload: Upload) -> None:
    """Unknown columns and places are assigned once."""
    table = [
        ["Wann", "Los", "Fertig", "Wo"],
        [date(2026, 2, 2), time(8, 0), time(12, 0), "Halle 3"],
        [date(2026, 2, 3), time(8, 0), time(12, 0), "Büro"],
        [date(2026, 2, 4), time(8, 0), time(12, 0), "Privat"],
        [date(2026, 2, 5), time(8, 0), time(12, 0), None],
    ]
    result = await upload(table)
    assert result["missing"] == ["start", "end"]
    assert result["days"] == []
    upload_id = result["upload_id"]
    columns = {"0": "date", "1": "start", "2": "end", "3": "location"}
    result = await command("import_preview", upload_id=upload_id, columns=columns)
    assert {x["label"]: x["location"] for x in result["labels"]} == {
        "Halle 3": None,
        "Büro": "office",
        "Privat": None,
        "": None,
    }
    assert (_status(result), result["unassigned"]) == ({"02-03": "new"}, 3)
    locations = {"Halle 3": "business_trip", "Privat": "skip", "": "homeoffice", "Büro": "office"}
    result = await command(
        "import_preview", upload_id=upload_id, columns=columns, locations=locations
    )
    assert (len(result["days"]), result["skipped"], result["unassigned"]) == (3, 1, 0)
    await command("import_apply", upload_id=upload_id, columns=columns, locations=locations)
    assert coordinator.storage.state["import_assignments"] == {
        # only what is not recognised anyway
        "columns": {"los": "start", "fertig": "end", "wo": "location"},
        "locations": {"halle 3": "business_trip", "privat": "skip", "": "homeoffice"},
    }

    table[1][0] = date(2026, 2, 10)
    result = await upload(table)
    assert (result["missing"], result["unassigned"], result["skipped"]) == ([], 0, 1)
    assert _status(result)["02-10"] == "new"


async def test_columns_can_be_changed(command: Command, upload: Upload) -> None:
    """A recognised column can be excluded; the header row can be set."""
    result = await upload(ROWS)
    columns = {str(c["index"]): c["role"] for c in result["columns"]}
    columns["3"] = None  # no break
    changed = await command("import_preview", upload_id=result["upload_id"], columns=columns)
    assert changed["days"][0]["sessions"][0]["break"] == 0
    await command("import_apply", upload_id=result["upload_id"], columns=columns)
    again = await command("import_preview", upload_id=result["upload_id"])
    assert again["columns"][3]["role"] is None

    changed = await command("import_preview", upload_id=result["upload_id"], header_row=3)
    assert changed["header_row"] == 3
    assert [c["header"] for c in changed["columns"]][:2] == [None, None]
    error = await command("import_preview", upload_id=result["upload_id"], columns={"0": "x"})
    assert error["code"] == "invalid_format"


async def test_several_sheets(command: Command, upload: Upload) -> None:
    """The first sheet with sessions is chosen; others can be selected."""
    result = await upload([["Deckblatt"], ["Name", "Abteilung"]], ROWS)
    assert (result["sheets"], result["sheet"]) == (["T0", "T1"], 1)
    result = await command("import_preview", upload_id=result["upload_id"], sheet=0)
    assert result["missing"] == ["start", "end"]
    error = await command("import_preview", upload_id=result["upload_id"], sheet=7)
    assert error["code"] == "upload_expired"


async def test_errors(command: Command, upload: Upload) -> None:
    """Wrong files and expired uploads are reported with a reason."""
    assert (await upload(ROWS, content=b"Datum;Beginn"))["code"] == "not_xlsx"
    assert (await upload(ROWS, content=b"\xd0\xcf\x11\xe0xx"))["code"] == "old_or_protected"
    error = await command("import_open", file_id="nope", name="x.xlsx")
    assert error["code"] == "upload_expired"
    error = await command("import_apply", upload_id="nope")
    assert error["code"] == "upload_expired"
    first = await upload(ROWS)
    for _ in range(MAX_UPLOADS):
        await upload(ROWS)
    assert (await command("import_preview", upload_id=first["upload_id"]))["code"] == (
        "upload_expired"
    )


async def test_many_days(coordinator, command: Command, upload: Upload) -> None:
    """A whole year: every past day gets its closing."""
    first = datetime(2025, 1, 1)
    table = [ROWS[0]] + [
        [(first + timedelta(days=i)).date(), time(8, 0), time(16, 0), 30, "Büro", None]
        for i in range(365)
    ]
    result = await upload(table)
    record = (await command("import_apply", upload_id=result["upload_id"]))["import"]
    assert (record["days"], record["sessions"]) == (365, 365)
    days = coordinator.ledger.closed_days(date(2025, 1, 1), date(2025, 12, 31))
    assert len(days) == 365
    assert {d.net_minutes for d in days} == {450}
    undone = await command("import_undo", import_id=record["id"])
    assert undone["removed"] == 365
    assert not coordinator.ledger.closed_days(date(2025, 1, 1), date(2025, 12, 31))
