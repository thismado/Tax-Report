"""Constants for the Arbeitszeit & Steuer integration."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

DOMAIN: Final = "arbeitszeit_steuer"

STORAGE_VERSION: Final = 1
STORAGE_KEY_STATE: Final = f"{DOMAIN}.state"
STORAGE_KEY_JOURNAL_PREFIX: Final = f"{DOMAIN}.journal_"

# Folders below the HA config directory
EXPORT_DIR: Final = "arbeitszeit_steuer/export"
IMPORT_DIR: Final = "arbeitszeit_steuer/import"

# Time of the daily closing record
CLOSING_HOUR: Final = 23
CLOSING_MINUTE: Final = 55


class Location(StrEnum):
    """Work location of a session."""

    HOMEOFFICE = "homeoffice"
    OFFICE = "office"
    BUSINESS_TRIP = "business_trip"


class DayType(StrEnum):
    """Type of a calendar day."""

    FREE = "free"
    HOMEOFFICE = "homeoffice"
    OFFICE = "office"
    BUSINESS_TRIP = "business_trip"
    VACATION = "vacation"
    SICK = "sick"
    HOLIDAY = "holiday"


# Options of the select "Heute": a location, not clocked in, or an absence
TODAY_OFF: Final = "off"
TODAY_MODES: Final = (
    Location.HOMEOFFICE.value,
    Location.OFFICE.value,
    Location.BUSINESS_TRIP.value,
    TODAY_OFF,
    DayType.VACATION.value,
    DayType.SICK.value,
    DayType.FREE.value,
)

WORK_DAY_TYPES: Final = frozenset({DayType.HOMEOFFICE, DayType.OFFICE, DayType.BUSINESS_TRIP})
# Reset by work on that day. A holiday is none of them: it stays a holiday when
# work is done on it, so all working time counts as overtime.
ABSENCE_DAY_TYPES: Final = frozenset({DayType.FREE, DayType.VACATION, DayType.SICK})

# Office > business trip > home office > free/vacation/sick/holiday
DAY_TYPE_PRIORITY: Final = {
    DayType.OFFICE: 3,
    DayType.BUSINESS_TRIP: 2,
    DayType.HOMEOFFICE: 1,
    DayType.FREE: 0,
    DayType.VACATION: 0,
    DayType.SICK: 0,
    DayType.HOLIDAY: 0,
}

LOCATION_TO_DAY_TYPE: Final = {
    Location.HOMEOFFICE: DayType.HOMEOFFICE,
    Location.OFFICE: DayType.OFFICE,
    Location.BUSINESS_TRIP: DayType.BUSINESS_TRIP,
}

# German labels used in notifications and CSV files (UI labels come from translations)
LOCATION_LABELS: Final = {
    Location.HOMEOFFICE: "Homeoffice",
    Location.OFFICE: "Büro",
    Location.BUSINESS_TRIP: "Dienstreise",
}
DAY_TYPE_LABELS: Final = {
    DayType.FREE: "Frei",
    DayType.HOMEOFFICE: "Homeoffice",
    DayType.OFFICE: "Büro",
    DayType.BUSINESS_TRIP: "Dienstreise",
    DayType.VACATION: "Urlaub",
    DayType.SICK: "Krank",
    DayType.HOLIDAY: "Feiertag",
}


class Source(StrEnum):
    """Origin of a journal entry or of a session boundary."""

    LAPTOP = "laptop"
    ZONE = "zone"
    BUSINESS_TRIP = "business_trip"
    APPLE_HOME = "apple_home"
    SERVICE = "service"
    UI = "ui"
    DASHBOARD = "dashboard"
    CORRECTION = "correction"
    SPLIT = "split"
    IMPORT = "import"
    CALENDAR = "calendar"
    REMINDER = "reminder"
    EVENING = "evening"
    SYSTEM = "system"


# ---------------------------------------------------------------------------
# Option keys (everything lives in config_entry.options)
# ---------------------------------------------------------------------------
CONF_PERSON: Final = "person"
CONF_OFFICE_ZONE: Final = "office_zone"
CONF_DISTANCE_KM: Final = "distance_km"

CONF_NOTIFY_SERVICE: Final = "notify_service"
CONF_REMINDER_TIME: Final = "reminder_time"
CONF_FORGOTTEN_HOURS: Final = "forgotten_hours"
CONF_SUGGESTION_REMINDER_MINUTES: Final = "suggestion_reminder_minutes"
CONF_EVENING_ENABLED: Final = "evening_enabled"
CONF_EVENING_TIME: Final = "evening_time"
CONF_DASHBOARD_PATH: Final = "dashboard_path"

CONF_WORKDAYS: Final = "workdays"
CONF_HOLIDAY_CALENDAR: Final = "holiday_calendar"
# days off every year that are no public holidays (see logic/days_off.py)
CONF_ANNUAL_DAYS_OFF: Final = "annual_days_off"
CONF_ABSENCE_CALENDARS: Final = "absence_calendars"
CONF_KEYWORDS_VACATION: Final = "keywords_vacation"
CONF_KEYWORDS_SICK: Final = "keywords_sick"
CONF_KEYWORDS_FREE: Final = "keywords_free"
CONF_WORKDAY_ENTITY: Final = "workday_entity"

CONF_DAILY_TARGET_HOURS: Final = "daily_target_hours"
CONF_BREAK_AUTO: Final = "break_auto"
CONF_BREAK_THRESHOLD_1: Final = "break_threshold_1_hours"
CONF_BREAK_MINUTES_1: Final = "break_minutes_1"
CONF_BREAK_THRESHOLD_2: Final = "break_threshold_2_hours"
CONF_BREAK_MINUTES_2: Final = "break_minutes_2"
CONF_BREAK_ROUND_UP: Final = "break_round_up"

CONF_LAPTOP_ENTITY: Final = "laptop_entity"
CONF_LAPTOP_ONLINE_MINUTES: Final = "laptop_online_minutes"
CONF_LAPTOP_OFFLINE_MINUTES: Final = "laptop_offline_minutes"

CONF_OFFICE_ZONE_DETECTION: Final = "office_zone_detection"

CONF_TRIP_CALENDAR: Final = "trip_calendar"
CONF_TRIP_KEYWORD: Final = "trip_keyword"
CONF_TRIP_DISTANCE_RULE: Final = "trip_distance_rule"
CONF_TRIP_DISTANCE_KM: Final = "trip_distance_km"
CONF_TRIP_POSITION_SOURCE: Final = "trip_position_source"

CONF_CAR_TRACKER: Final = "car_tracker"
CONF_ODOMETER_SENSOR: Final = "odometer_sensor"
# address of the parked car ("Strasse 1, 20095 Hamburg, Deutschland")
CONF_CAR_ADDRESS_SENSOR: Final = "car_address_sensor"
CONF_LIST_PRICE: Final = "list_price"
CONF_EV_FACTOR: Final = "ev_factor"
# Business trips: tax-free reimbursement by the employer ("full"/"none") and
# whether breakfast is usually provided after an overnight stay
CONF_TRIP_REIMBURSEMENT: Final = "trip_reimbursement"
CONF_TRIP_BREAKFAST: Final = "trip_breakfast_default"

CONF_TAX_OVERRIDES: Final = "tax_overrides"


def conf_actions_start(location: Location) -> str:
    """Option key for entities switched on when a session at ``location`` starts."""
    return f"actions_{location.value}_start"


def conf_actions_end(location: Location) -> str:
    """Option key for entities switched off when a session at ``location`` ends."""
    return f"actions_{location.value}_end"


POSITION_SOURCE_PERSON: Final = "person"
POSITION_SOURCE_CAR: Final = "car"

WEEKDAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# Options with a setting entity; changing only these needs no reload
LIVE_KEYS: Final = frozenset(
    {
        CONF_DAILY_TARGET_HOURS,
        CONF_WORKDAYS,
        CONF_BREAK_AUTO,
        CONF_REMINDER_TIME,
        CONF_EVENING_ENABLED,
        CONF_EVENING_TIME,
    }
)

# default of version 0.1 (YAML example dashboard), replaced by the created one
OLD_DEFAULT_DASHBOARD_PATH: Final = "/dashboard-arbeitszeit/0"

DEFAULT_OPTIONS: Final[dict] = {
    CONF_DISTANCE_KM: 0,
    CONF_REMINDER_TIME: "20:00:00",
    CONF_FORGOTTEN_HOURS: 10,
    CONF_SUGGESTION_REMINDER_MINUTES: 30,
    CONF_EVENING_ENABLED: True,
    CONF_EVENING_TIME: "21:00:00",
    CONF_DASHBOARD_PATH: "/arbeitszeit-steuer/0",
    CONF_WORKDAYS: ["mon", "tue", "wed", "thu", "fri"],
    CONF_ANNUAL_DAYS_OFF: [],
    CONF_ABSENCE_CALENDARS: [],
    CONF_KEYWORDS_VACATION: "Urlaub",
    CONF_KEYWORDS_SICK: "krank",
    CONF_KEYWORDS_FREE: "frei",
    CONF_DAILY_TARGET_HOURS: 8.0,
    CONF_BREAK_AUTO: True,
    CONF_BREAK_THRESHOLD_1: 6.0,
    CONF_BREAK_MINUTES_1: 30,
    CONF_BREAK_THRESHOLD_2: 9.0,
    CONF_BREAK_MINUTES_2: 45,
    CONF_BREAK_ROUND_UP: True,
    CONF_LAPTOP_ONLINE_MINUTES: 2,
    CONF_LAPTOP_OFFLINE_MINUTES: 10,
    CONF_OFFICE_ZONE_DETECTION: True,
    CONF_TRIP_KEYWORD: "Dienstreise",
    CONF_TRIP_DISTANCE_RULE: False,
    CONF_TRIP_DISTANCE_KM: 30,
    CONF_TRIP_POSITION_SOURCE: POSITION_SOURCE_PERSON,
    CONF_LIST_PRICE: 0,
    CONF_EV_FACTOR: "1",
    CONF_TRIP_REIMBURSEMENT: "full",
    CONF_TRIP_BREAKFAST: True,
    CONF_TAX_OVERRIDES: {},
}

# Notification action identifiers: ARBZ_<ACTION>_<suggestion id>
ACTION_PREFIX: Final = "ARBZ"
EVENT_NOTIFICATION_ACTION: Final = "mobile_app_notification_action"

# Signal sent through the dispatcher when the data changed
SIGNAL_UPDATED: Final = f"{DOMAIN}_updated"
# the options changed (sent after applying them live or after a reload)
SIGNAL_SETTINGS: Final = f"{DOMAIN}_settings"
