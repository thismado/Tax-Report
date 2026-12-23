"""Sensors: working time, balance, suggestions and the tax evaluation."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .companion import UNRECORDED, status_info
from .const import LOCATION_LABELS
from .coordinator import (
    ArbeitszeitConfigEntry,
    ArbeitszeitCoordinator,
    ArbeitszeitData,
    TaxSnapshot,
)
from .entity import DEVICE_TAX_CURRENT, DEVICE_TAX_PREVIOUS, DEVICE_WORK, ArbeitszeitEntity
from .ledger import DaySummary
from .logic.split import local_midnight

PARALLEL_UPDATES = 0


def _hours(minutes: int) -> float:
    return round(minutes / 60, 2)


def _clock(value: datetime | None) -> str | None:
    return dt_util.as_local(value).strftime("%H:%M") if value else None


def _day_attributes(summary: DaySummary) -> dict[str, Any]:
    work = summary.work
    return {
        "tagestyp": summary.day_type.value,
        "brutto_min": work.gross_minutes,
        "pausen_erfasst_min": work.recorded_break_minutes,
        "pausenabzug_min": work.deduction_minutes,
        "netto_min": work.net_minutes,
        "sitzungen": [
            {
                "id": span.session_id,
                "start": _clock(span.start),
                "ende": None if span.is_open else _clock(span.end),
                "ort": span.location.value,
                "laufend": span.is_open,
            }
            for span in summary.sessions
        ],
        "sitzungen_text": ", ".join(
            f"{_clock(s.start)}–{'…' if s.is_open else _clock(s.end)} {LOCATION_LABELS[s.location]}"
            for s in summary.sessions
        ),
        "dienstwagen_ankunft": _clock(summary.car_arrival),
        "dienstwagen_abfahrt": _clock(summary.car_departure),
        "dienstwagen_genutzt": summary.company_car_used,
        "ueberschriebener_tagestyp": (
            summary.overridden_day_type.value if summary.overridden_day_type else None
        ),
    }


# ---------------------------------------------------------------------------
# Working time device
# ---------------------------------------------------------------------------
@dataclass(frozen=True, kw_only=True)
class WorkSensorDescription(SensorEntityDescription):
    """Description of a working time sensor."""

    value_fn: Callable[[ArbeitszeitData], Any]
    attr_fn: Callable[[ArbeitszeitData], dict[str, Any]] | None = None
    reset_fn: Callable[[ArbeitszeitData], date] | None = None


def _period_attr(data: ArbeitszeitData) -> dict[str, Any]:
    return {"stand": data.now.date().isoformat()}


def _saldo_attr(data: ArbeitszeitData) -> dict[str, Any]:
    return {"bis_einschliesslich": (data.now.date() - timedelta(days=1)).isoformat()}


def _week_start(data: ArbeitszeitData) -> date:
    today = data.now.date()
    return today - timedelta(days=today.weekday())


_HOURS = {
    "native_unit_of_measurement": UnitOfTime.HOURS,
    "device_class": SensorDeviceClass.DURATION,
    "suggested_display_precision": 1,
}

WORK_SENSORS: tuple[WorkSensorDescription, ...] = (
    WorkSensorDescription(
        key="work_today",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: _hours(d.today.net_minutes),
        attr_fn=lambda d: {**_day_attributes(d.today), "soll_min": d.target_minutes},
        reset_fn=lambda d: d.now.date(),
        **_HOURS,
    ),
    WorkSensorDescription(
        key="work_week",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: _hours(d.week_minutes),
        attr_fn=_period_attr,
        reset_fn=_week_start,
        **_HOURS,
    ),
    WorkSensorDescription(
        key="work_month",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: _hours(d.month_minutes),
        attr_fn=_period_attr,
        reset_fn=lambda d: d.now.date().replace(day=1),
        **_HOURS,
    ),
    WorkSensorDescription(
        key="work_year",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: _hours(d.year_minutes),
        attr_fn=_period_attr,
        reset_fn=lambda d: d.now.date().replace(month=1, day=1),
        **_HOURS,
    ),
    WorkSensorDescription(
        key="saldo_week",
        value_fn=lambda d: _hours(d.saldo_week),
        attr_fn=_saldo_attr,
        **_HOURS,
    ),
    WorkSensorDescription(
        key="saldo_month",
        value_fn=lambda d: _hours(d.saldo_month),
        attr_fn=_saldo_attr,
        **_HOURS,
    ),
    WorkSensorDescription(
        key="saldo_year",
        value_fn=lambda d: _hours(d.saldo_year),
        attr_fn=_saldo_attr,
        **_HOURS,
    ),
    WorkSensorDescription(
        key="current_session",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.open_session.start if d.open_session else None,
        attr_fn=lambda d: (
            {
                "ort": d.open_session.location.value,
                "quelle": d.open_session.source.value,
                "sitzung_id": d.open_session.id,
                "dauer_min": max(0, int((d.now - d.open_session.start).total_seconds() // 60)),
            }
            if d.open_session
            else {}
        ),
    ),
    WorkSensorDescription(
        key="open_suggestions",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.open_suggestions,
    ),
    WorkSensorDescription(
        key="target_reached",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.target_reached_at,
        attr_fn=lambda d: {
            "soll_min": d.target_minutes,
            "pause_min": d.target_break_minutes,
            "erreicht": bool(d.target_reached_at and d.target_reached_at <= d.now),
        },
    ),
)


class WorkSensor(ArbeitszeitEntity, SensorEntity):
    """Sensor of the working time device."""

    entity_description: WorkSensorDescription

    def __init__(
        self, coordinator: ArbeitszeitCoordinator, description: WorkSensorDescription
    ) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """State."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Attributes."""
        if self.entity_description.attr_fn is None:
            return None
        return self.entity_description.attr_fn(self.coordinator.data)

    @property
    def last_reset(self) -> datetime | None:
        """Start of the period."""
        if self.entity_description.reset_fn is None:
            return None
        return local_midnight(
            self.entity_description.reset_fn(self.coordinator.data),
            dt_util.get_default_time_zone(),
        )


class OpenSuggestionsSensor(WorkSensor):
    """Number of open suggestions with their texts."""

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """List of the open suggestions."""
        assistant = self.coordinator.assistant
        return {
            "vorschlaege": [
                {
                    "id": s.id,
                    "art": s.kind.value,
                    "ort": s.location.value if s.location else None,
                    "zeit": _clock(s.proposed_at),
                    "text": assistant.describe(s) if assistant else None,
                    **(assistant.card_content(s) if assistant else {}),
                }
                for s in self.coordinator.open_suggestions()
            ]
        }


class SummarySensor(ArbeitszeitEntity, SensorEntity):
    """Short status for Companion app widgets, watch and Siri ("Kurzstatus").

    The attribute ``kurzstatus: true`` finds the sensor in templates whatever
    its entity ID (see docs/companion-app.md).
    """

    _unrecorded_attributes = UNRECORDED

    def __init__(self, coordinator: ArbeitszeitCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, DEVICE_WORK, "summary")

    def _info(self) -> dict[str, Any]:
        return status_info(self.coordinator.data, self.hass.config.language)

    @property
    def native_value(self) -> str:
        """Short text, e.g. "Büro · 7:45"."""
        return self._info()["kurz"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Values and lines for widgets."""
        info = self._info()
        del info["kurz"]
        return {"kurzstatus": True, **info}


# ---------------------------------------------------------------------------
# Tax devices
# ---------------------------------------------------------------------------
@dataclass(frozen=True, kw_only=True)
class TaxSensorDescription(SensorEntityDescription):
    """Description of a tax sensor."""

    value_fn: Callable[[TaxSnapshot], Any]
    attr_fn: Callable[[TaxSnapshot], dict[str, Any]] | None = None
    open_trip_attr: bool = False  # current year: departure of the trip in progress
    sites_attr: bool = False  # current year: running three-month periods


_EUR = {
    "native_unit_of_measurement": "EUR",
    "device_class": SensorDeviceClass.MONETARY,
    "suggested_display_precision": 2,
}


def _money(value: Decimal) -> float:
    return float(value)


TAX_SENSORS: tuple[TaxSensorDescription, ...] = (
    TaxSensorDescription(
        key="home_office_days",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.counts.home_office_days,
        attr_fn=lambda t: {"hoechstens": t.params.home_office_max_days},
    ),
    TaxSensorDescription(
        key="office_days",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.counts.office_days,
    ),
    TaxSensorDescription(
        key="company_car_trips",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.counts.company_car_trips,
        attr_fn=lambda t: {"grenze": t.params.single_trip_max_trips},
    ),
    TaxSensorDescription(
        key="business_trip_days",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.counts.business_trip_days,
    ),
    TaxSensorDescription(
        key="business_trips",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.travel.trips,
        attr_fn=lambda t: {
            "eintaegig": t.travel.single_trips,
            "mehrtaegig": t.travel.multi_day_trips,
            "tage_teilpauschale": t.travel.days_partial,
            "tage_vollpauschale": t.travel.days_full,
            "tage_dreimonatsfrist_abgelaufen": t.travel.days_expired,
        },
        open_trip_attr=True,
        sites_attr=True,
    ),
    TaxSensorDescription(
        key="meal_allowance",
        value_fn=lambda t: _money(t.travel.net),
        attr_fn=lambda t: {
            "pauschalen": _money(t.travel.allowance),
            "kuerzungen": _money(t.travel.cut),
            "erstattet": _money(t.travel.reimbursed),
            "absetzbar": _money(t.travel.deductible),
        },
        open_trip_attr=True,
        **_EUR,
    ),
    TaxSensorDescription(
        key="vacation_days",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.counts.vacation_days,
    ),
    TaxSensorDescription(
        key="sick_days",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.counts.sick_days,
    ),
    TaxSensorDescription(
        key="home_office_allowance",
        value_fn=lambda t: _money(t.result.home_office_allowance),
        attr_fn=lambda t: {
            "tage_angerechnet": t.result.home_office_days_counted,
            "satz_je_tag": t.params.home_office_rate,
        },
        **_EUR,
    ),
    TaxSensorDescription(
        key="commute_allowance",
        value_fn=lambda t: _money(t.result.commute_allowance),
        attr_fn=lambda t: {"je_buerotag": _money(t.result.commute_allowance_per_day)},
        **_EUR,
    ),
    TaxSensorDescription(
        key="flat_rate_value",
        value_fn=lambda t: _money(t.result.flat_rate_value),
        attr_fn=lambda t: {
            "monatlich": _money(t.result.flat_rate_monthly),
            "hochrechnung_jahr": _money(t.result.flat_rate_value_full_year),
            "listenpreis_angesetzt": _money(t.result.list_price_effective),
            "monate_mit_wagen": t.params.car_months,
        },
        **_EUR,
    ),
    TaxSensorDescription(
        key="single_trip_value",
        value_fn=lambda t: _money(t.result.single_trip_value),
        attr_fn=lambda t: {
            "je_fahrt": _money(t.result.single_trip_value_per_trip),
            "fahrten_angerechnet": t.result.single_trip_trips_counted,
        },
        **_EUR,
    ),
    TaxSensorDescription(
        key="difference",
        value_fn=lambda t: _money(t.result.difference),
        **_EUR,
    ),
    TaxSensorDescription(
        key="remaining_trips",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.result.remaining_trips,
    ),
)


class TaxSensor(ArbeitszeitEntity, SensorEntity):
    """Tax figure of the current or previous year."""

    entity_description: TaxSensorDescription

    def __init__(
        self,
        coordinator: ArbeitszeitCoordinator,
        device: str,
        description: TaxSensorDescription,
    ) -> None:
        """Initialise."""
        super().__init__(coordinator, device, description.key)
        self.entity_description = description
        self._device = device

    @property
    def _snapshot(self) -> TaxSnapshot:
        data = self.coordinator.data
        return data.tax_current if self._device == DEVICE_TAX_CURRENT else data.tax_previous

    @property
    def native_value(self) -> Any:
        """State."""
        return self.entity_description.value_fn(self._snapshot)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Year and details."""
        snapshot = self._snapshot
        attributes: dict[str, Any] = {"jahr": snapshot.year}
        if self.entity_description.attr_fn is not None:
            attributes.update(self.entity_description.attr_fn(snapshot))
        if self.entity_description.open_trip_attr and self._device == DEVICE_TAX_CURRENT:
            trip = self.coordinator.data.open_trip
            attributes["laufende_reise_seit"] = trip.start.isoformat() if trip else None
        if self.entity_description.sites_attr and self._device == DEVICE_TAX_CURRENT:
            attributes["dreimonatsfristen"] = self._sites()
        return attributes

    def _sites(self) -> list[dict[str, Any]]:
        """Running three-month periods per place."""
        today = self.coordinator.data.now.date()
        return [
            {
                "ort": p.place,
                "beginn": p.start.isoformat() if p.start else None,
                "ende": p.end.isoformat() if p.end else None,
                "abgelaufen": p.expired(today),
                "letzter_tag_vor_ort": p.last.isoformat(),
                "neubeginn_ab": p.restart.isoformat(),
            }
            for p in self.coordinator.data.sites
        ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArbeitszeitConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        (OpenSuggestionsSensor if d.key == "open_suggestions" else WorkSensor)(coordinator, d)
        for d in WORK_SENSORS
    ]
    entities.append(SummarySensor(coordinator))
    for device in (DEVICE_TAX_CURRENT, DEVICE_TAX_PREVIOUS):
        entities.extend(TaxSensor(coordinator, device, d) for d in TAX_SENSORS)
    async_add_entities(entities)
