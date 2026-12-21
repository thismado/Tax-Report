"""Tests for the entities of the three devices."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.arbeitszeit_steuer.const import DOMAIN, Location, Source

from .conftest import SetupIntegration

TZ = ZoneInfo("Europe/Berlin")


def _eid(hass: HomeAssistant, platform: str, unique_suffix: str) -> str:
    registry = er.async_get(hass)
    for entry in registry.entities.values():
        if (
            entry.platform == DOMAIN
            and entry.unique_id.endswith(unique_suffix)
            and (entry.domain == platform)
        ):
            return entry.entity_id
    raise AssertionError(f"{platform} {unique_suffix} not found")


async def test_devices_and_entities(
    hass: HomeAssistant, setup_integration: SetupIntegration
) -> None:
    """Three devices with their entities."""
    entry = await setup_integration()
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 3
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    domains = sorted(e.domain for e in entities)
    assert domains.count("sensor") == 11 + 2 * 14
    assert domains.count("switch") == 4 + 9
    assert domains.count("number") == 1
    assert domains.count("time") == 2
    assert domains.count("select") == 3
    assert domains.count("binary_sensor") == 2


async def test_switch_select_and_sensors(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """Clock in with the switch, change the location with the select."""
    entry = await setup_integration(at="2026-03-02T08:12:00+01:00")
    coordinator = entry.runtime_data
    work_switch = _eid(hass, "switch", "_work_active")
    location_select = _eid(hass, "select", "_work_location")
    today_sensor = _eid(hass, "sensor", "_work_today")
    target_sensor = _eid(hass, "sensor", "_target_reached")
    session_sensor = _eid(hass, "sensor", "_current_session")
    workday_sensor = _eid(hass, "binary_sensor", "_workday_today")

    assert hass.states.get(workday_sensor).state == STATE_ON
    assert hass.states.get(work_switch).state == STATE_OFF
    await hass.services.async_call(
        "select", "select_option", {"entity_id": location_select, "option": "office"}, blocking=True
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": work_switch}, blocking=True)
    assert coordinator.open_session.location == Location.OFFICE
    assert coordinator.open_session.source == Source.UI
    assert hass.states.get(work_switch).state == STATE_ON

    freezer.move_to(datetime(2026, 3, 2, 11, 54, tzinfo=TZ))
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(today_sensor)
    assert float(state.state) == 3.7
    assert state.attributes["unit_of_measurement"] == "h"
    assert state.attributes["sitzungen"][0]["laufend"] is True
    assert hass.states.get(target_sensor).state == "2026-03-02T15:42:00+00:00"
    assert hass.states.get(session_sensor).state == "2026-03-02T07:12:00+00:00"

    # changing the location while clocked in switches the session
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": location_select, "option": "homeoffice"},
        blocking=True,
    )
    assert coordinator.open_session.location == Location.HOMEOFFICE
    await hass.services.async_call("switch", "turn_off", {"entity_id": work_switch}, blocking=True)
    assert coordinator.open_session is None


async def test_apple_home_switches(
    hass: HomeAssistant, setup_integration: SetupIntegration, freezer: FrozenDateTimeFactory
) -> None:
    """The location switches stamp directly."""
    entry = await setup_integration(at="2026-03-02T07:58:00+01:00")
    coordinator = entry.runtime_data
    office = _eid(hass, "switch", "_apple_home_office")
    home = _eid(hass, "switch", "_apple_home_homeoffice")
    await hass.services.async_call("switch", "turn_on", {"entity_id": office}, blocking=True)
    assert coordinator.open_session.source == Source.APPLE_HOME
    assert hass.states.get(office).state == STATE_ON
    assert hass.states.get(home).state == STATE_OFF
    # turning off another location does nothing
    await hass.services.async_call("switch", "turn_off", {"entity_id": home}, blocking=True)
    assert coordinator.open_session is not None
    freezer.move_to(datetime(2026, 3, 2, 16, 45, tzinfo=TZ))
    await hass.services.async_call("switch", "turn_off", {"entity_id": office}, blocking=True)
    assert coordinator.open_session is None
    assert hass.states.get(office).state == STATE_OFF


async def test_day_type_select(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Choosing vacation makes today no working day."""
    entry = await setup_integration()
    select = _eid(hass, "select", "_day_type_today")
    workday = _eid(hass, "binary_sensor", "_workday_today")
    assert hass.states.get(select).state == "free"
    await hass.services.async_call(
        "select", "select_option", {"entity_id": select, "option": "vacation"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(select).state == "vacation"
    assert hass.states.get(select).attributes["gesetzt"] == "vacation"
    assert hass.states.get(workday).state == STATE_OFF
    assert hass.states.get(workday).attributes["grund"] == "vacation"
    assert entry.runtime_data.data.target_minutes == 0


async def test_tax_sensors(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Tax sensors carry the year and EUR values."""
    entry = await setup_integration(list_price=50000, ev_factor="0_25")
    coordinator = entry.runtime_data
    from datetime import date, time

    await coordinator.async_correct_session(date(2026, 2, 27), time(8), time(16), Location.OFFICE)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    current = next(
        e
        for e in registry.entities.values()
        if e.unique_id.endswith("_tax_current_single_trip_value")
    )
    state = hass.states.get(current.entity_id)
    assert state.attributes["jahr"] == 2026
    assert float(state.state) == 6.25
    assert state.attributes["unit_of_measurement"] == "EUR"
    previous = next(
        e
        for e in registry.entities.values()
        if e.unique_id.endswith("_tax_previous_remaining_trips")
    )
    state = hass.states.get(previous.entity_id)
    assert state.attributes["jahr"] == 2025
    assert state.state == "180"


GERMAN_ENTITY_IDS = {
    "binary_sensor.arbeitszeit_ausstempeln_vergessen",
    "binary_sensor.arbeitszeit_heute_arbeitstag",
    "select.arbeitszeit_arbeitsort",
    "select.arbeitszeit_heute",
    "select.arbeitszeit_tagestyp_heute",
    "sensor.arbeitszeit_aktuelle_sitzung",
    "sensor.arbeitszeit_heute",
    "sensor.arbeitszeit_jahr",
    "sensor.arbeitszeit_kurzstatus",
    "sensor.arbeitszeit_monat",
    "sensor.arbeitszeit_offene_vorschlage",
    "sensor.arbeitszeit_saldo_jahr",
    "sensor.arbeitszeit_saldo_monat",
    "sensor.arbeitszeit_saldo_woche",
    "sensor.arbeitszeit_soll_erreicht_um",
    "sensor.arbeitszeit_woche",
    "switch.arbeitszeit_arbeit_aktiv",
    "switch.arbeitszeit_stempel_buro",
    "switch.arbeitszeit_stempel_dienstreise",
    "switch.arbeitszeit_stempel_homeoffice",
    # settings
    "number.arbeitszeit_tagessoll",
    "switch.arbeitszeit_abendfrage",
    "switch.arbeitszeit_automatischer_pausenabzug",
    *(
        f"switch.arbeitszeit_arbeitstag_{day}"
        for day in ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
    ),
    "time.arbeitszeit_abendfrage_um",
    "time.arbeitszeit_vergessen_um",
}
TAX_SUFFIXES = {
    "burotage",
    "burotage_mit_dienstwagen",
    "dienstreisen",
    "dienstreisetage",
    "differenz_zugunsten_einzelbewertung",
    "entfernungspauschale",
    "geldwerter_vorteil_0002",
    "geldwerter_vorteil_003",
    "homeoffice_pauschale",
    "homeoffice_tage",
    "krankheitstage",
    "urlaubstage",
    "verbleibende_fahrten_bis_180",
    "verpflegungspauschalen",
}


async def test_german_entity_ids(hass: HomeAssistant, setup_integration: SetupIntegration) -> None:
    """Entity ids on a German system (used by the dashboard example and the README)."""
    hass.config.language = "de"
    entry = await setup_integration()
    ids = {
        e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    expected = set(GERMAN_ENTITY_IDS)
    for device in ("steuer_laufendes_jahr", "steuer_vorjahr"):
        expected |= {f"sensor.{device}_{suffix}" for suffix in TAX_SUFFIXES}
    assert ids == expected
