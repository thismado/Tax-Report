"""Tests for the CSV import of old data and the CSV export."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest

from custom_components.arbeitszeit_steuer.const import DOMAIN, DayType, Location

from .conftest import SetupIntegration

HEADER = "Home Assistant notifications (Log started: 2026-01-05T07:00:00+00:00)\n" + "-" * 80 + "\n"
SESSIONS = HEADER + (
    "2026-01-05;08:00;16:30;510;Homeoffice\n"
    "2026-01-06;07:58;16:24;506;Büro\n"
    "2026-01-07;22:00;01:00;180;Homeoffice\n"
    "2026-01-08;08:00;12:00;240;Homeoffice\n"
    "2026-01-08;08:00;12:00;240;Homeoffice\n"
    "2026-01-08;11:00;13:00;120;Büro\n"
    "kaputt\n"
)
DAYS = HEADER + (
    "2026-01-05;Homeoffice;8.0;12000\n"
    "2026-01-06;Büro;7.93;12050.5\n"
    "2026-01-09;Urlaub;0;12050.5\n"
    "2026-01-10;Frei;0;unknown\n"
    "2026-01-11;Quatsch;0;1\n"
)


@pytest.fixture
def config_dir(hass: HomeAssistant, tmp_path: Path) -> Path:
    """Use a temporary config directory."""
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "arbeitszeit_steuer" / "import").mkdir(parents=True)
    return tmp_path


async def _import(hass: HomeAssistant, name: str) -> dict:
    return await hass.services.async_call(
        DOMAIN, "import_csv", {"datei": name}, blocking=True, return_response=True
    )


async def test_import_sessions(
    hass: HomeAssistant, setup_integration: SetupIntegration, config_dir: Path
) -> None:
    """Sessions of the YAML package are imported, split and deduplicated."""
    (config_dir / "arbeitszeit_steuer" / "import" / "sitzungen.csv").write_text(
        SESSIONS, encoding="utf-8"
    )
    entry = await setup_integration()
    coordinator = entry.runtime_data
    result = await _import(hass, "sitzungen.csv")
    assert result["format"] == "sessions"
    assert result["sitzungen"] == 4
    assert result["uebersprungen"] == 1
    assert len(result["fehler"]) == 1  # overlap; the garbage line is ignored
    ledger = coordinator.ledger
    assert [(s.location, s.end.hour) for s in ledger.sessions(date(2026, 1, 6))] == [
        (Location.OFFICE, 16),
        (Location.HOMEOFFICE, 0),
    ]
    assert ledger.sessions(date(2026, 1, 7))[0].start.hour == 0
    # past days got closings
    closing = ledger.closing(date(2026, 1, 5))
    assert closing is not None
    assert closing.net_minutes == 480

    again = await _import(hass, "sitzungen.csv")
    assert again["sitzungen"] == 0
    assert again["uebersprungen"] == 5


async def test_import_days(
    hass: HomeAssistant, setup_integration: SetupIntegration, config_dir: Path
) -> None:
    """Day types and odometer readings; "Frei" is not imported."""
    (config_dir / "arbeitszeit_steuer" / "import" / "tage.csv").write_text(DAYS, encoding="utf-8")
    entry = await setup_integration()
    coordinator = entry.runtime_data
    result = await _import(hass, "tage.csv")
    assert result["format"] == "days"
    assert result["tagestypen"] == 3
    assert result["kilometerstaende"] == 3
    assert len(result["fehler"]) == 1
    ledger = coordinator.ledger
    assert ledger.manual_day_type(date(2026, 1, 9)) == DayType.VACATION
    assert ledger.manual_day_type(date(2026, 1, 10)) is None
    summary = ledger.summarize(date(2026, 1, 6), coordinator.settings.day_settings)
    assert summary.day_type == DayType.OFFICE
    assert summary.odometer_end == 12050.5
    assert coordinator.data.tax_current.counts.vacation_days == 1


async def test_import_errors(
    hass: HomeAssistant, setup_integration: SetupIntegration, config_dir: Path
) -> None:
    """Missing files, paths outside the allowlist and unknown formats."""
    await setup_integration()
    with pytest.raises(ServiceValidationError):
        await _import(hass, "fehlt.csv")
    with pytest.raises(ServiceValidationError):
        await _import(hass, "/etc/passwd")
    with pytest.raises(ServiceValidationError):
        await _import(hass, "..")
    (config_dir / "arbeitszeit_steuer" / "import" / "anders.csv").write_text("a;b;c\n")
    with pytest.raises(ServiceValidationError):
        await _import(hass, "anders.csv")


async def test_export(
    hass: HomeAssistant, setup_integration: SetupIntegration, config_dir: Path
) -> None:
    """Three files with semicolon, decimal comma and BOM."""
    (config_dir / "arbeitszeit_steuer" / "import" / "sitzungen.csv").write_text(
        SESSIONS, encoding="utf-8"
    )
    await setup_integration(distance_km=25, list_price=50000, ev_factor="0_25")
    await _import(hass, "sitzungen.csv")
    await hass.services.async_call(
        DOMAIN,
        "correct_trip",
        {
            "abfahrt": "2026-01-07 18:00",
            "rueckkehr": "2026-01-08 20:00",
            "orte": "2026-01-08=Hamburg",
            "notiz": "Messe",
            "erstattet": 0,
        },
        blocking=True,
    )
    result = await hass.services.async_call(
        DOMAIN,
        "export",
        {"von": "2026-01-05", "bis": "2026-01-09"},
        blocking=True,
        return_response=True,
    )
    files = [Path(p) for p in result["dateien"]]
    assert [f.name for f in files] == [
        "sitzungen_2026-01-05_2026-01-09.csv",
        "tage_2026-01-05_2026-01-09.csv",
        "reisen_2026-01-05_2026-01-09.csv",
        "steuer_2026.csv",
    ]
    raw = files[0].read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    lines = raw.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("Datum;Start;Ende;Minuten;Ort")
    assert lines[1].startswith("2026-01-05;08:00;16:30;510;Homeoffice")
    assert lines[3].startswith("2026-01-06;22:00;24:00;120;Homeoffice")
    assert lines[4].startswith("2026-01-07;00:00;01:00;60;Homeoffice")

    days = files[1].read_text(encoding="utf-8-sig").splitlines()
    assert days[1].startswith("2026-01-05;Mo;Homeoffice;8,50;0,00;0,50;8,00;8,00;0,00;nein")
    assert days[2].split(";")[2] == "Büro"
    assert days[2].split(";")[10] == "ja"

    trips = files[2].read_text(encoding="utf-8-sig").splitlines()
    assert trips[0].startswith("Reise;Abfahrt;Rückkehr;Art;Datum;Ort;Abwesenheit")
    # breakfast after the night by default, nothing reimbursed
    head = "1;2026-01-07 18:00;2026-01-08 20:00;mehrtägig"
    assert trips[1:] == [
        f"{head};2026-01-07;;6,00;14,00;;0,00;0,00;14,00;;Messe",
        f"{head};2026-01-08;Hamburg;20,00;14,00;Frühstück;5,60;0,00;8,40;;Messe",
    ]

    tax = files[3].read_text(encoding="utf-8-sig")
    assert "Dienstreisen mehrtägig;1" in tax
    assert "Tage ohne Pauschale (Dreimonatsfrist abgelaufen);0" in tax
    assert "Verpflegungsmehraufwand absetzbar (€);22,40" in tax
    assert "Bürotage;1" in tax
    assert "Geldwerter Vorteil 0,002 % je Fahrt (€);6,25" in tax
    assert "ersetzt keine Steuerberatung" in tax

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "export", {"von": "2026-02-01", "bis": "2026-01-01"}, blocking=True
        )
