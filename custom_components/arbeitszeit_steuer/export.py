"""CSV export: sessions, days, business trips and tax overview.

Files use ``;`` as separator, a decimal comma and UTF-8 with BOM so that
Numbers and Excel open them directly. The first five session columns match
the CSV of the former YAML package (Datum;Start;Ende;Minuten;Ort).
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import DAY_TYPE_LABELS, EXPORT_DIR, LOCATION_LABELS, DayType
from .ledger import target_for_day

if TYPE_CHECKING:
    from .coordinator import ArbeitszeitCoordinator

WEEKDAY_LABELS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
DISCLAIMER = (
    "Hilfe für die Steuererklärung, ersetzt keine Steuerberatung. "
    "Die Integration ist kein Fahrtenbuch."
)


def de_number(value: float | Decimal | int | None, digits: int = 2) -> str:
    """Format with decimal comma (empty for ``None``)."""
    if value is None:
        return ""
    return f"{float(value):.{digits}f}".replace(".", ",")


def _hours(minutes: int) -> str:
    return de_number(minutes / 60, 2)


def _clock(value: datetime | None) -> str:
    return dt_util.as_local(value).strftime("%H:%M") if value else ""


def _end_clock(day: date, end: datetime) -> str:
    """End time; a part ending at midnight is written as 24:00."""
    local = dt_util.as_local(end)
    return "24:00" if local.date() > day else local.strftime("%H:%M")


def _yes_no(value: bool | None) -> str:
    if value is None:
        return ""
    return "ja" if value else "nein"


def write_csv(path: Path, rows: list[list[Any]]) -> None:
    """Write rows (runs in the executor)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerows(rows)


def session_rows(coordinator: ArbeitszeitCoordinator, first: date, last: date) -> list[list[Any]]:
    """One row per effective session."""
    rows: list[list[Any]] = [
        ["Datum", "Start", "Ende", "Minuten", "Ort", "Quelle", "Quelle Ende", "Notiz", "ID"]
    ]
    day = first
    while day <= last:
        for session in coordinator.ledger.sessions(day):
            minutes = int((session.end - session.start).total_seconds() // 60)
            rows.append(
                [
                    day.isoformat(),
                    _clock(session.start),
                    _end_clock(day, session.end),
                    minutes,
                    LOCATION_LABELS[session.location],
                    session.source.value,
                    session.source_end.value if session.source_end else "",
                    session.note or "",
                    session.id,
                ]
            )
        day += timedelta(days=1)
    return rows


def day_rows(coordinator: ArbeitszeitCoordinator, first: date, last: date) -> list[list[Any]]:
    """One row per calendar day (closing record if available, else live)."""
    rows: list[list[Any]] = [
        [
            "Datum",
            "Wochentag",
            "Tagestyp",
            "Brutto (h)",
            "Pausen erfasst (h)",
            "Pausenabzug (h)",
            "Netto (h)",
            "Soll (h)",
            "Saldo (h)",
            "Bürofahrt",
            "Dienstwagen",
            "Km Beginn",
            "Km Ende",
            "Dienstwagen Ankunft Büro",
            "Dienstwagen Abfahrt Büro",
            "Feiertag",
            "Unbestätigte Vorschläge",
            "Abschluss-Revision",
        ]
    ]
    settings = coordinator.settings.day_settings
    now = dt_util.now()
    today = now.date()
    open_session = coordinator.open_session
    day = first
    while day <= last:
        summary = coordinator.ledger.summarize(day, settings, open_session, now)
        closing = coordinator.ledger.closing(day) if day < today else None
        if closing is not None:
            target = closing.target_minutes
            holiday = closing.holiday
            unconfirmed = closing.unconfirmed_suggestions
            revision: Any = closing.revision
        else:
            status = coordinator.workday.status(day)
            target = target_for_day(summary.day_type, status.scheduled, settings.target_minutes)
            holiday = status.holiday
            unconfirmed = ""
            revision = ""
        work = summary.work
        rows.append(
            [
                day.isoformat(),
                WEEKDAY_LABELS[day.weekday()],
                DAY_TYPE_LABELS[summary.day_type],
                _hours(work.gross_minutes),
                _hours(work.recorded_break_minutes),
                _hours(work.deduction_minutes),
                _hours(work.net_minutes),
                _hours(target),
                _hours(work.net_minutes - target),
                _yes_no(summary.day_type == DayType.OFFICE),
                _yes_no(summary.company_car_used),
                de_number(summary.odometer_start, 1),
                de_number(summary.odometer_end, 1),
                _clock(summary.car_arrival),
                _clock(summary.car_departure),
                holiday or "",
                unconfirmed,
                revision,
            ]
        )
        day += timedelta(days=1)
    return rows


def tax_rows(coordinator: ArbeitszeitCoordinator, year: int) -> list[list[Any]]:
    """Tax overview of a year."""
    now = dt_util.now()
    snap = coordinator.tax_snapshot(year, coordinator.open_session, now)
    r, c, p = snap.result, snap.counts, snap.params
    stand = now.date().isoformat() if year == now.year else f"{year}-12-31"
    return [
        ["Position", "Wert"],
        ["Jahr", year],
        ["Stand", stand],
        ["Homeoffice-Tage", c.home_office_days],
        [f"davon angerechnet (höchstens {p.home_office_max_days})", r.home_office_days_counted],
        ["Homeoffice-Pauschale (€)", de_number(r.home_office_allowance)],
        ["Bürotage", c.office_days],
        ["Entfernung (km)", coordinator.settings.distance_km],
        ["Entfernungspauschale je Bürotag (€)", de_number(r.commute_allowance_per_day)],
        ["Entfernungspauschale (€)", de_number(r.commute_allowance)],
        ["Bürotage mit Dienstwagen", c.company_car_trips],
        ["Listenpreis angesetzt (€)", de_number(r.list_price_effective, 0)],
        ["Monate mit Dienstwagen", p.car_months],
        ["Geldwerter Vorteil 0,03 % bis Stand (€)", de_number(r.flat_rate_value)],
        ["Geldwerter Vorteil 0,03 % ganzes Jahr (€)", de_number(r.flat_rate_value_full_year)],
        ["Geldwerter Vorteil 0,002 % je Fahrt (€)", de_number(r.single_trip_value_per_trip)],
        [
            f"Fahrten angerechnet (höchstens {p.single_trip_max_trips})",
            r.single_trip_trips_counted,
        ],
        ["Geldwerter Vorteil 0,002 % (€)", de_number(r.single_trip_value)],
        ["Differenz zugunsten Einzelbewertung (€)", de_number(r.difference)],
        ["Verbleibende Fahrten", r.remaining_trips],
        ["Dienstreisetage", c.business_trip_days],
        ["Dienstreisen eintägig", snap.travel.single_trips],
        ["Dienstreisen mehrtägig", snap.travel.multi_day_trips],
        [
            f"Tage mit {de_number(p.meal_allowance_partial)} € (An-/Abreise, eintägig)",
            snap.travel.days_partial,
        ],
        [f"Tage mit {de_number(p.meal_allowance_full)} € (Zwischentage)", snap.travel.days_full],
        ["Tage ohne Pauschale (Dreimonatsfrist abgelaufen)", snap.travel.days_expired],
        ["Verpflegungspauschalen (€)", de_number(snap.travel.allowance)],
        ["Kürzung für Mahlzeiten (€)", de_number(snap.travel.cut)],
        ["Vom Arbeitgeber erstattet (€)", de_number(snap.travel.reimbursed)],
        ["Verpflegungsmehraufwand absetzbar (€)", de_number(snap.travel.deductible)],
        ["Urlaubstage", c.vacation_days],
        ["Krankheitstage", c.sick_days],
        ["Hinweis", DISCLAIMER],
    ]


_MEAL_LABELS = {"f": "Frühstück", "m": "Mittagessen", "a": "Abendessen"}


def trip_rows(coordinator: ArbeitszeitCoordinator, first: date, last: date) -> list[list[Any]]:
    """Business trips touching ``first``..``last``, one row per calendar day."""
    rows: list[list[Any]] = [
        [
            "Reise",
            "Abfahrt",
            "Rückkehr",
            "Art",
            "Datum",
            "Ort",
            "Abwesenheit (h)",
            "Pauschale (€)",
            "Mahlzeiten",
            "Kürzung (€)",
            "Erstattet (€)",
            "Absetzbar (€)",
            "Dreimonatsfrist",
            "Notiz",
        ]
    ]
    periods = coordinator.site_periods()
    for number, trip in enumerate(
        (
            t
            for t in coordinator.ledger.trips()
            if dt_util.as_local(t.start).date() <= last and dt_util.as_local(t.end).date() >= first
        ),
        start=1,
    ):
        result = coordinator.trip_result(trip, periods)
        kind = "mehrtägig" if result.overnight else "eintägig"
        for day in result.days:
            rows.append(
                [
                    number,
                    dt_util.as_local(trip.start).strftime("%Y-%m-%d %H:%M"),
                    dt_util.as_local(trip.end).strftime("%Y-%m-%d %H:%M"),
                    kind,
                    day.day.isoformat(),
                    (trip.places or {}).get(day.day.isoformat(), ""),
                    _hours(day.minutes),
                    de_number(day.allowance),
                    ", ".join(_MEAL_LABELS[m] for m in day.meals),
                    de_number(day.cut),
                    de_number(day.reimbursed),
                    de_number(day.deductible),
                    "ausgenommen" if trip.unlimited else "abgelaufen" if day.expired else "",
                    trip.note or "",
                ]
            )
    return rows


async def async_export(
    coordinator: ArbeitszeitCoordinator, first: date, last: date
) -> dict[str, Any]:
    """Write the CSV files and return their paths."""
    hass = coordinator.hass
    folder = Path(hass.config.path(EXPORT_DIR))
    suffix = f"{first.isoformat()}_{last.isoformat()}"
    files: dict[str, list[list[Any]]] = {
        f"sitzungen_{suffix}.csv": session_rows(coordinator, first, last),
        f"tage_{suffix}.csv": day_rows(coordinator, first, last),
        f"reisen_{suffix}.csv": trip_rows(coordinator, first, last),
    }
    for year in range(first.year, last.year + 1):
        files[f"steuer_{year}.csv"] = tax_rows(coordinator, year)
    written: list[str] = []
    for name, rows in files.items():
        path = folder / name
        await hass.async_add_executor_job(write_csv, path, rows)
        written.append(str(path))
    return {"dateien": written}
