"""Holidays never reduce the balance (issue #10)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.calendar import DATA_COMPONENT, CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.arbeitszeit_steuer.config_flow import validate_section
from custom_components.arbeitszeit_steuer.const import (
    CONF_ABSENCE_CALENDARS,
    CONF_ANNUAL_DAYS_OFF,
    CONF_HOLIDAY_CALENDAR,
    CONF_WORKDAY_ENTITY,
    CONF_WORKDAYS,
    DOMAIN,
    DayType,
    Location,
    Source,
)
from custom_components.arbeitszeit_steuer.coordinator import ArbeitszeitCoordinator
from custom_components.arbeitszeit_steuer.logic.days_off import (
    day_off_names,
    normalize_days_off,
    parse_day_off,
)
from custom_components.arbeitszeit_steuer.models import DayClosingEntry, DayTypeEntry, SessionEntry

from .conftest import SetupIntegration

EASTER = date(2026, 4, 6)  # Monday
NEXT_DAY = "2026-04-07T08:10:00+02:00"
SENSOR = "binary_sensor.workday"
EVENTS = {
    "calendar.feiertage": [(date(2026, 4, 3), "Karfreitag"), (EASTER, "Ostermontag")],
    "calendar.anderes_land": [(date(2026, 4, 1), "Regionaler Feiertag")],
    "calendar.urlaub": [(date(2026, 4, 8), "Urlaub")],
}


# ---------------------------------------------------------------------------
# Days off every year
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("christmas_eve", (12, 24)),
        ("24.12.", (12, 24)),
        (" 1.5 ", (5, 1)),
        ("29.02.", (2, 29)),
        ("31.02.", None),
        ("24.13.", None),
        ("Heiligabend", None),
        ("24.12.2026", None),
        ("", None),
    ],
)
def test_parse_day_off(value: str, expected: tuple[int, int] | None) -> None:
    """Known days and DD.MM."""
    assert parse_day_off(value) == expected


def test_days_off_values() -> None:
    """Values are stored in one form and get a name."""
    values = ["31.12", "15.8.", "24.12.", "christmas_eve", "quatsch"]
    assert normalize_days_off(values) == ["15.08.", "christmas_eve", "new_years_eve", "quatsch"]
    assert day_off_names(values, "de") == {
        (8, 15): "Jedes Jahr frei",
        (12, 24): "Heiligabend",
        (12, 31): "Silvester",
    }
    assert day_off_names(["24.12."], "en") == {(12, 24): "Christmas Eve"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
class _Calendar(CalendarEntity):
    """Calendar with fixed all-day events."""

    def __init__(self, entity_id: str) -> None:
        self.entity_id = entity_id
        self._attr_name = entity_id

    @property
    def event(self) -> CalendarEvent | None:
        """No current event."""
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """All events."""
        return [
            CalendarEvent(start=day, end=date.fromordinal(day.toordinal() + 1), summary=name)
            for day, name in EVENTS[self.entity_id]
        ]


async def _add_calendar(hass: HomeAssistant, entity_id: str = "calendar.feiertage") -> _Calendar:
    """Load a calendar with the calendar component of Home Assistant."""
    assert await async_setup_component(hass, "calendar", {})
    calendar = _Calendar(entity_id)
    await hass.data[DATA_COMPONENT].async_add_entities([calendar])
    return calendar


@dataclass
class _Workday:
    """Service of the integration "Workday" and the days it is off."""

    off: set[date] = field(default_factory=set)
    asked: list[date] = field(default_factory=list)


def _add_workday(hass: HomeAssistant, *off: date) -> _Workday:
    """A sensor of the integration "Workday" that can be asked for a date."""
    workday = _Workday(set(off))
    er.async_get(hass).async_get_or_create(
        "binary_sensor", "workday", "w1", suggested_object_id="workday"
    )

    async def _check_date(call: ServiceCall) -> dict[str, Any]:
        day = call.data["check_date"]
        workday.asked.append(day)
        return {call.data["entity_id"]: {"workday": day not in workday.off}}

    hass.services.async_register(
        "workday", "check_date", _check_date, supports_response=SupportsResponse.ONLY
    )
    return workday


type Tick = Callable[..., Any]


@pytest.fixture
def tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Tick:
    """Move the clock and fire the timers."""

    async def _tick(at: str) -> None:
        freezer.move_to(at)
        async_fire_time_changed(hass, datetime.fromisoformat(at))
        await hass.async_block_till_done()

    return _tick


async def _pass_easter(tick: Tick) -> None:
    """Close Easter Monday and go on to the next morning."""
    await tick("2026-04-06T23:55:00+02:00")
    await tick("2026-04-07T00:00:00+02:00")
    await tick(NEXT_DAY)


async def _set_options(hass: HomeAssistant, entry: MockConfigEntry, **options: Any) -> None:
    hass.config_entries.async_update_entry(entry, options={**entry.options, **options})
    await hass.async_block_till_done()


def _easter(entry: MockConfigEntry) -> tuple[DayType, str | None, int, int]:
    """Day type, holiday, target of Easter Monday and the balance of the week."""
    coordinator: ArbeitszeitCoordinator = entry.runtime_data
    closing = coordinator.ledger.closing(EASTER)
    assert closing is not None
    return (
        closing.day_type,
        closing.holiday,
        closing.target_minutes,
        coordinator.data.saldo_week,
    )


NEUTRAL = (DayType.HOLIDAY, "Ostermontag", 0, 0)
NEUTRAL_UNNAMED = (DayType.HOLIDAY, None, 0, 0)
MISSED = (DayType.FREE, None, 480, -480)
AT_EASTER = "2026-04-06T08:00:00+02:00"


# ---------------------------------------------------------------------------
# The cases of the issue
# ---------------------------------------------------------------------------
async def test_holiday_calendar(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """The day type of a public holiday is "holiday", the balance stays."""
    await _add_calendar(hass)
    entry = await setup_integration(at=AT_EASTER, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    assert entry.runtime_data.data.today.day_type == DayType.HOLIDAY
    await _pass_easter(tick)
    assert _easter(entry) == NEUTRAL


async def test_nothing_configured(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """Without a source the user marks the holiday; "free" stays a flexitime day."""
    entry = await setup_integration(at=AT_EASTER)
    await _pass_easter(tick)
    assert _easter(entry) == MISSED
    coordinator = entry.runtime_data
    for name in ("free", "holiday"):
        await hass.services.async_call(
            DOMAIN, "set_tagestyp", {"datum": "2026-04-06", "typ": name}, blocking=True
        )
        assert _easter(entry) == (MISSED if name == "free" else NEUTRAL_UNNAMED)
    # automatic again
    await coordinator.async_set_day_type(EASTER, None)
    assert _easter(entry) == MISSED


async def test_calendar_chosen_later(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """Choosing the calendar corrects the holidays of the last twelve months."""
    await _add_calendar(hass)
    entry = await setup_integration(at=AT_EASTER)
    await _pass_easter(tick)
    assert _easter(entry) == MISSED
    await tick("2026-04-07T23:55:00+02:00")
    await tick("2026-12-28T08:00:00+01:00")
    await _set_options(hass, entry, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    ledger = entry.runtime_data.ledger
    assert ledger.closing(EASTER).target_minutes == 0
    assert ledger.closing(EASTER).day_type == DayType.HOLIDAY
    # Good Friday was before the installation: still without a closing
    assert ledger.closing(date(2026, 4, 3)) is None
    # an ordinary day keeps its target
    assert ledger.closing(date(2026, 4, 7)).target_minutes == 480


async def test_calendar_not_readable(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """A holiday missed because the calendar was not available is found later."""
    calendar = await _add_calendar(hass)
    await calendar.async_remove()
    entry = await setup_integration(at=AT_EASTER, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    await _pass_easter(tick)
    assert _easter(entry) == MISSED
    await _add_calendar(hass)
    await tick("2026-04-07T08:35:00+02:00")
    assert _easter(entry) == NEUTRAL


async def test_restart_before_calendar_is_loaded(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
    tick: Tick,
) -> None:
    """Home Assistant was off on the holiday; at the start the calendar is missing."""
    calendar = await _add_calendar(hass)
    entry = await setup_integration(
        at="2026-04-05T08:00:00+02:00", **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"}
    )
    await hass.config_entries.async_unload(entry.entry_id)
    await calendar.async_remove()
    freezer.move_to(NEXT_DAY)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _easter(entry) == MISSED
    await _add_calendar(hass)
    await tick("2026-04-07T08:35:00+02:00")
    assert _easter(entry) == NEUTRAL


async def test_recorded_holiday_survives_missing_calendar(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """A calendar that is not available removes no known holiday."""
    calendar = await _add_calendar(hass)
    entry = await setup_integration(at=AT_EASTER, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    await calendar.async_remove()
    await tick("2026-04-06T12:35:00+02:00")
    await _pass_easter(tick)
    assert _easter(entry) == NEUTRAL


async def test_missing_absence_calendar_hides_no_holiday(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """The calendars are read separately."""
    await _add_calendar(hass)
    entry = await setup_integration(
        at=AT_EASTER,
        **{
            CONF_HOLIDAY_CALENDAR: "calendar.feiertage",
            CONF_ABSENCE_CALENDARS: ["calendar.geloescht"],
        },
    )
    await _pass_easter(tick)
    assert _easter(entry) == NEUTRAL


@pytest.mark.parametrize("platform", ["workday", "template"])
async def test_workday_sensor_is_recorded(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick, platform: str
) -> None:
    """Later corrections do not bring the target back, for any kind of sensor."""
    if platform == "workday":
        _add_workday(hass, EASTER)
    hass.states.async_set(SENSOR, "off")
    entry = await setup_integration(at=AT_EASTER, **{CONF_WORKDAY_ENTITY: SENSOR})
    assert entry.runtime_data.data.today.day_type == DayType.HOLIDAY
    assert entry.runtime_data.data.status.reason == "workday_entity"
    await tick("2026-04-06T23:55:00+02:00")
    hass.states.async_set(SENSOR, "on")
    await tick("2026-04-07T00:00:00+02:00")
    await tick(NEXT_DAY)
    assert _easter(entry) == NEUTRAL_UNNAMED
    coordinator = entry.runtime_data
    await coordinator.async_set_day_type(EASTER, DayType.FREE)
    assert coordinator.data.saldo_week == 0
    await coordinator.async_set_day_type(EASTER, None)
    assert _easter(entry) == NEUTRAL_UNNAMED
    # the next day is an ordinary workday again
    assert coordinator.data.status.is_workday
    assert coordinator.data.today.day_type == DayType.FREE


async def test_workday_sensor_missed_day(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Home Assistant was off: the integration "Workday" is asked for the date."""
    workday = _add_workday(hass, EASTER)
    hass.states.async_set(SENSOR, "on")
    entry = await setup_integration(at="2026-04-02T08:00:00+02:00", **{CONF_WORKDAY_ENTITY: SENSOR})
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to(NEXT_DAY)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _easter(entry) == NEUTRAL_UNNAMED
    # weekends need no question, and a day off is not asked again
    assert date(2026, 4, 4) not in workday.asked
    workday.asked.clear()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert workday.asked == [date(2026, 4, 2), date(2026, 4, 3)]


async def test_workday_sensor_not_ready(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """The integration "Workday" is loaded after ours: asked again later."""
    er.async_get(hass).async_get_or_create(
        "binary_sensor", "workday", "w1", suggested_object_id="workday"
    )
    entry = await setup_integration(at=AT_EASTER, **{CONF_WORKDAY_ENTITY: SENSOR})
    await _pass_easter(tick)
    assert _easter(entry) == MISSED
    _add_workday(hass, EASTER)
    hass.states.async_set(SENSOR, "on")
    await tick("2026-04-07T08:35:00+02:00")
    assert _easter(entry) == NEUTRAL_UNNAMED


# ---------------------------------------------------------------------------
# Update, options and limits
# ---------------------------------------------------------------------------
async def test_update_from_older_version(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """Closings of version 0.8: a missed holiday and one only the sensor knew."""
    await _add_calendar(hass)
    hass.states.async_set(SENSOR, "on")
    entry = await setup_integration(
        at="2026-04-14T08:00:00+02:00",
        **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage", CONF_WORKDAY_ENTITY: SENSOR},
    )
    coordinator = entry.runtime_data
    bridge_day = date(2026, 4, 7)
    await coordinator.async_append(
        [
            DayClosingEntry(day=EASTER, scheduled_workday=True, target_minutes=480),
            DayClosingEntry(day=bridge_day, scheduled_workday=False, target_minutes=0),
            DayClosingEntry(day=date(2026, 4, 8), scheduled_workday=True, target_minutes=480),
            DayClosingEntry(day=date(2026, 4, 11), scheduled_workday=False),  # Saturday
        ],
        reclose=False,
    )
    del coordinator.storage.state["holiday_sources"]
    await coordinator.storage.async_save_state()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    ledger = entry.runtime_data.ledger
    assert ledger.closing(EASTER).holiday == "Ostermontag"
    assert ledger.closing(EASTER).target_minutes == 0
    assert ledger.closing(date(2026, 4, 8)).target_minutes == 480
    assert ledger.closing(date(2026, 4, 11)).day_type == DayType.FREE
    # the day off reported by the sensor is kept when the day is corrected
    await entry.runtime_data.async_set_day_type(bridge_day, DayType.FREE)
    assert ledger.closing(bridge_day).target_minutes == 0
    # nothing is written twice
    count = len(ledger.entries_for_day(EASTER))
    await tick("2026-04-15T00:00:00+02:00")
    assert len(ledger.entries_for_day(EASTER)) == count


async def test_christmas_eve_across_the_year(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """Days off chosen in January correct the closed days of December."""
    hass.config.language = "de"
    entry = await setup_integration(at="2026-12-23T08:00:00+01:00")
    for day in (23, 24, 30, 31):
        await tick(f"2026-12-{day}T23:55:00+01:00")
    await tick("2027-01-04T08:00:00+01:00")
    eve = date(2026, 12, 24)
    assert entry.runtime_data.ledger.closing(eve).saldo_minutes == -480

    await _set_options(hass, entry, **{CONF_ANNUAL_DAYS_OFF: ["christmas_eve", "new_years_eve"]})
    ledger = entry.runtime_data.ledger
    closings = {day: ledger.closing(date(2026, 12, day)) for day in (23, 24, 30, 31)}
    assert {day: c.saldo_minutes for day, c in closings.items()} == {
        23: -480,
        24: 0,
        30: -480,
        31: 0,
    }
    assert (closings[24].day_type, closings[24].holiday) == (DayType.HOLIDAY, "Heiligabend")
    assert closings[31].holiday == "Silvester"
    assert ledger.closing(date(2025, 12, 24)) is None

    # chosen by mistake: the days get their target back
    await _set_options(hass, entry, **{CONF_ANNUAL_DAYS_OFF: ["new_years_eve"]})
    ledger = entry.runtime_data.ledger
    assert ledger.closing(eve).saldo_minutes == -480
    assert ledger.closing(date(2026, 12, 31)).saldo_minutes == 0


async def test_changed_and_removed_calendar(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """Another calendar replaces the holidays, removing it keeps them."""
    await _add_calendar(hass)
    await _add_calendar(hass, "calendar.anderes_land")
    entry = await setup_integration(
        at="2026-04-01T08:00:00+02:00", **{CONF_HOLIDAY_CALENDAR: "calendar.anderes_land"}
    )
    for day in ("01", "02", "03", "06"):
        await tick(f"2026-04-{day}T23:55:00+02:00")
    await tick(NEXT_DAY)

    def _holidays() -> list[int]:
        closings = entry.runtime_data.ledger.closed_days(date(2026, 4, 1), EASTER)
        return [c.day.day for c in closings if c.holiday]

    assert _holidays() == [1]
    await _set_options(hass, entry, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    assert _holidays() == [3, 6]
    options = {k: v for k, v in entry.options.items() if k != CONF_HOLIDAY_CALENDAR}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    assert _holidays() == [3, 6]


async def test_work_on_a_holiday(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """All working time counts as overtime, also on a holiday set by the user."""
    await _add_calendar(hass)
    entry = await setup_integration(
        at="2026-04-02T08:00:00+02:00", **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"}
    )
    coordinator = entry.runtime_data
    thursday = date(2026, 4, 2)
    await coordinator.async_set_day_type(thursday, DayType.HOLIDAY)
    assert coordinator.data.target_minutes == 0
    assert not coordinator.data.status.is_workday
    assert coordinator.data.status.reason == "holiday"
    # clocking in keeps the holiday (a vacation day would be reset)
    await coordinator.async_set_today("homeoffice")
    assert coordinator.ledger.user_day_type(thursday) == DayType.HOLIDAY
    await tick("2026-04-02T10:00:00+02:00")
    await coordinator.async_set_today("off")
    assert coordinator.data.today.day_type == DayType.HOMEOFFICE
    assert coordinator.data.today.overridden_day_type is None
    await tick("2026-04-02T23:55:00+02:00")
    await tick("2026-04-03T08:00:00+02:00")
    assert coordinator.data.saldo_week == 120
    assert coordinator.data.tax_current.counts.home_office_days == 1

    await coordinator.async_start(Location.OFFICE)
    await tick("2026-04-03T11:00:00+02:00")
    await coordinator.async_stop()
    await tick("2026-04-03T23:55:00+02:00")
    await tick("2026-04-04T08:00:00+02:00")
    assert coordinator.data.saldo_week == 120 + 180


async def test_today_select_and_counts(
    hass: HomeAssistant, setup_integration: SetupIntegration, tick: Tick
) -> None:
    """Automations keep "free"; a holiday is no vacation day."""
    hass.config.language = "de"
    await _add_calendar(hass)
    entry = await setup_integration(at=AT_EASTER, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    assert hass.states.get("select.arbeitszeit_heute").state == "free"
    assert hass.states.get("select.arbeitszeit_tagestyp_heute").state == "holiday"
    assert hass.states.get("sensor.arbeitszeit_kurzstatus").state == "Ostermontag"
    await entry.runtime_data.async_set_day_type(EASTER, DayType.HOLIDAY)
    assert hass.states.get("select.arbeitszeit_heute").state == "free"
    counts = entry.runtime_data.data.tax_current.counts
    assert (counts.vacation_days, counts.sick_days, counts.office_days) == (0, 0, 0)
    await tick("2026-04-07T08:35:00+02:00")
    await entry.runtime_data.async_set_day_type(date(2026, 4, 7), DayType.HOLIDAY)
    assert hass.states.get("sensor.arbeitszeit_kurzstatus").state == "Feiertag"


async def test_vacation_days_over_easter(
    hass: HomeAssistant,
    setup_integration: SetupIntegration,
    tick: Tick,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A vacation takes no vacation days on weekends and holidays, also afterwards."""
    hass.config.language = "de"
    vacation = [(date(2026, 4, day), "Urlaub") for day in range(2, 9)]  # Thursday to Wednesday
    monkeypatch.setitem(EVENTS, "calendar.urlaub", vacation)
    await _add_calendar(hass)
    await _add_calendar(hass, "calendar.urlaub")
    entry = await setup_integration(
        at="2026-04-02T08:00:00+02:00", **{CONF_ABSENCE_CALENDARS: ["calendar.urlaub"]}
    )

    def vacation_days() -> int:
        return int(hass.states.get("sensor.steuer_laufendes_jahr_urlaubstage").state)

    counted = []
    for day in range(2, 9):
        await tick(f"2026-04-0{day}T12:35:00+02:00")
        counted.append(vacation_days())
        await tick(f"2026-04-0{day}T23:55:00+02:00")
        assert vacation_days() == counted[-1]
        await tick(f"2026-04-0{day + 1}T00:00:00+02:00")
    # holidays are not known yet
    assert counted == [1, 2, 2, 2, 3, 4, 5]

    await _set_options(hass, entry, **{CONF_HOLIDAY_CALENDAR: "calendar.feiertage"})
    assert vacation_days() == 3
    # the days are still shown as vacation and the balance is neutral
    for day, _ in vacation:
        closing = entry.runtime_data.ledger.closing(day)
        assert (closing.day_type, closing.saldo_minutes) == (DayType.VACATION, 0)

    # another day by hand, then it becomes a day off every year
    await entry.runtime_data.async_set_day_type(date(2026, 4, 9), DayType.VACATION)
    assert vacation_days() == 4
    await _set_options(hass, entry, **{CONF_ANNUAL_DAYS_OFF: ["09.04."]})
    assert vacation_days() == 3
    # fewer workdays from now on: the past vacation stays as it was
    await _set_options(hass, entry, **{CONF_WORKDAYS: ["mon", "tue", "wed"]})
    assert vacation_days() == 3


async def test_import_before_installation(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Imported days know the holidays; the days in between get no closing."""
    await _add_calendar(hass)
    workday = _add_workday(hass, date(2026, 4, 2))
    hass.states.async_set(SENSOR, "on")
    entry = await setup_integration(
        at="2026-05-04T08:00:00+02:00",
        **{
            CONF_HOLIDAY_CALENDAR: "calendar.feiertage",
            CONF_WORKDAY_ENTITY: SENSOR,
            CONF_ANNUAL_DAYS_OFF: ["31.03."],
        },
    )
    coordinator = entry.runtime_data
    days = [date(2026, 3, 30), date(2026, 4, 2), EASTER, date(2026, 4, 8)]
    await coordinator.async_import_entries(
        [
            SessionEntry(
                day=day,
                start=datetime.fromisoformat(f"{day}T08:00:00+02:00"),
                end=datetime.fromisoformat(f"{day}T10:00:00+02:00"),
                location=Location.OFFICE,
                source=Source.IMPORT,
            )
            for day in days
        ]
    )
    closings = coordinator.ledger.closed_days(date(2026, 3, 1), date(2026, 4, 30))
    assert [(c.day, c.target_minutes) for c in closings] == [
        (days[0], 480),
        (days[1], 0),
        (days[2], 0),
        (days[3], 480),
    ]
    assert set(workday.asked) == set(days)


async def test_csv_import_and_export(
    hass: HomeAssistant, setup_integration: SetupIntegration, tmp_path: Path
) -> None:
    """The CSV files know the day type."""
    hass.config.config_dir = str(tmp_path)
    folder = tmp_path / "arbeitszeit_steuer" / "import"
    folder.mkdir(parents=True)
    (folder / "tage.csv").write_text("Datum;Tagestyp\n2026-04-06;Feiertag\n", encoding="utf-8")
    entry = await setup_integration(at=NEXT_DAY)
    await hass.services.async_call(
        DOMAIN, "import_csv", {"datei": "tage.csv"}, blocking=True, return_response=True
    )
    assert entry.runtime_data.ledger.user_day_type(EASTER) == DayType.HOLIDAY
    response = await hass.services.async_call(
        DOMAIN,
        "export",
        {"von": "2026-04-06", "bis": "2026-04-06"},
        blocking=True,
        return_response=True,
    )
    texts = [
        (tmp_path / "arbeitszeit_steuer" / "export" / Path(name).name).read_text("utf-8-sig")
        for name in response["dateien"]
    ]
    assert any("Feiertag" in line for text in texts for line in text.splitlines()[1:])


# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------
async def test_options_are_checked(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Dates are normalized; anything else is refused."""
    entry = await setup_integration()
    options, errors = validate_section(
        hass, "worktime", "absence", {CONF_ANNUAL_DAYS_OFF: ["24.12", "1.8."]}, entry.options
    )
    assert not errors
    assert options[CONF_ANNUAL_DAYS_OFF] == ["01.08.", "christmas_eve"]
    options, errors = validate_section(
        hass, "worktime", "absence", {CONF_ANNUAL_DAYS_OFF: ["Weihnachten"]}, entry.options
    )
    assert errors == {CONF_ANNUAL_DAYS_OFF: "invalid_day_off"}
    assert options == dict(entry.options)

    # options dialog of Home Assistant
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "worktime"}
    )
    target = {
        "daily_target_hours": 8,
        "break_auto": True,
        "break_threshold_1_hours": 6,
        "break_minutes_1": 30,
        "break_threshold_2_hours": 9,
        "break_minutes_2": 45,
        "break_round_up": True,
    }
    page = {"target": target, "workdays": {"workdays": ["mon"]}}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**page, "absence": {CONF_ANNUAL_DAYS_OFF: ["32.12."]}}
    )
    assert result["errors"] == {"base": "invalid_day_off"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**page, "absence": {CONF_ANNUAL_DAYS_OFF: ["31.12."]}}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_ANNUAL_DAYS_OFF] == ["new_years_eve"]


def test_journal_entry_round_trip() -> None:
    """New fields are stored; older entries without them can still be read."""
    entry = DayTypeEntry(day=EASTER, day_off="Silvester", no_workday=True, source=Source.CALENDAR)
    data = entry.to_dict()
    assert DayTypeEntry.from_dict({k: v for k, v in data.items() if k != "kind"}) == entry
    old = {k: v for k, v in data.items() if k not in ("kind", "day_off", "no_workday")}
    restored = DayTypeEntry.from_dict(old)
    assert (restored.day_off, restored.no_workday) == (None, False)
