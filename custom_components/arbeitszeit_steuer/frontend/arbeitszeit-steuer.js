/*
 * Arbeitszeit & Steuer – Lovelace cards.
 *
 * Plain web components without a build step. The cards never contain entity
 * ids: they refer to entities by the key of the integration ("work_today",
 * "tax_current.office_days" …) and resolve it through the WebSocket command
 * arbeitszeit_steuer/subscribe_entities (unique id → current entity id).
 * Renamed entity ids, other names, areas or languages keep working.
 */

const VERSION = "0.9.0";
const DOMAIN = "arbeitszeit_steuer";
const LOCATIONS = ["homeoffice", "office", "business_trip"];
const DAY_TYPES = [
  "homeoffice", "office", "business_trip", "vacation", "sick", "holiday", "free",
];
const LOCATION_ICONS = {
  homeoffice: "mdi:home-account",
  office: "mdi:office-building",
  business_trip: "mdi:airplane",
};
const ABSENCES = ["vacation", "sick", "free"];
const ABSENCE_ICONS = {
  vacation: "mdi:beach",
  sick: "mdi:emoticon-sick-outline",
  free: "mdi:calendar-blank",
  holiday: "mdi:calendar-star",
};

// ---------------------------------------------------------------------------
// Texts
// ---------------------------------------------------------------------------
const STRINGS = {
  de: {
    title: "Arbeitszeit",
    running: "Eingestempelt",
    not_running: "Nicht eingestempelt",
    since: "seit",
    today: "Heute",
    target_at: "Soll erreicht",
    target_done: "erreicht",
    saldo_week: "Saldo Woche",
    sessions: "Sitzungen",
    car: "Dienstwagen am Büro",
    arrival: "Ankunft",
    departure: "Abfahrt",
    forgotten: "Ausstempeln vergessen?",
    overridden: "Eingetragen war {old}; durch die Sitzungen zählt der Tag als {new}.",
    stop: "Feierabend",
    day_line: "Tag",
    entered: "eingetragen",
    change: "Ändern",
    homeoffice: "Homeoffice",
    office: "Büro",
    business_trip: "Dienstreise",
    vacation: "Urlaub",
    sick: "Krank",
    free: "Frei",
    free_flex: "Frei (Gleittag, zählt ins Minus)",
    automatic: "Automatisch",
    suggestions: "Vorschläge",
    no_suggestions: "Keine offenen Vorschläge.",
    ok: "OK",
    correction: "Korrigieren",
    tab_sessions: "Sitzungen",
    tab_day_type: "Tagestyp",
    tab_export: "Export",
    tab_import: "Import",
    date: "Datum",
    start: "Start",
    end: "Ende",
    location: "Ort",
    reason: "Begründung (optional)",
    duration: "Dauer (min)",
    break: "Pause",
    running_short: "läuft",
    no_entries: "Keine Sitzungen an diesem Tag.",
    add_session: "Sitzung nachtragen",
    add_break: "Pause nachtragen",
    edit: "Bearbeiten",
    remove: "Entfernen",
    discard: "Verwerfen",
    save: "Speichern",
    cancel: "Abbrechen",
    confirm_remove: "Sitzung {range} entfernen? Das Original bleibt im Protokoll.",
    confirm_discard:
      "Laufende Sitzung seit {start} verwerfen? Sie zählt nicht als Arbeitszeit; die Ende-Aktionen laufen.",
    confirm_remove_break: "Pause {range} entfernen?",
    net: "Netto",
    gross: "Brutto",
    breaks: "Pausen",
    target: "Soll",
    day_type: "Tagestyp",
    company_car: "Dienstwagen genutzt",
    yes: "Ja",
    no: "Nein",
    current: "aktuell",
    holiday: "Feiertag",
    from: "Von",
    to: "Bis",
    export: "Exportieren",
    exported: "Gespeichert:",
    imp_intro:
      "Arbeitszeiten aus einer Excel-Datei (.xlsx) übernehmen. Vor dem Speichern siehst du eine Vorschau.",
    imp_choose: "Excel-Datei wählen",
    imp_other_file: "Andere Datei",
    imp_reading: "Datei wird gelesen …",
    imp_sheet: "Tabellenblatt",
    imp_columns: "Spalten",
    imp_columns_missing: "Bitte ordne diese Spalten zu: {roles}. Das merkt sich die Integration.",
    imp_header_row: "Zeile mit den Überschriften (0 = keine)",
    imp_column: "Spalte {letter}",
    imp_example: "z. B. {value}",
    imp_role_: "nicht verwenden",
    imp_role_kind: "Start oder Ende",
    imp_role_date: "Datum (auch mit Uhrzeit)",
    imp_role_time: "Uhrzeit",
    imp_role_start: "Beginn",
    imp_role_end: "Ende",
    imp_role_break: "Pause",
    imp_role_location: "Ort",
    imp_role_note: "Notiz",
    imp_places: "Orte",
    imp_place_none: "ohne Angabe",
    imp_place_choose: "bitte wählen",
    imp_place_skip: "nicht importieren",
    imp_preview: "Vorschau",
    imp_nothing: "Keine Arbeitszeiten gefunden. Prüfe das Tabellenblatt und die Spalten.",
    imp_n_new: "Neue Tage",
    imp_n_existing: "Schon vorhanden",
    imp_n_conflict: "Mit anderen Zeiten vorhanden",
    imp_n_running: "Läuft gerade, wird ausgelassen",
    imp_n_issues: "Nicht lesbare Zeilen",
    imp_n_unassigned: "Sitzungen ohne zugeordneten Ort",
    imp_n_skipped: "Sitzungen ausgelassen (Ort)",
    imp_n_future: "Sitzungen in der Zukunft, werden ausgelassen",
    imp_n_without_times: "Zeilen ohne Uhrzeiten",
    imp_n_repeated: "Doppelte Zeilen",
    imp_conflicts_hint: "Diese Tage bleiben, wie sie sind, außer du ersetzt sie durch die Excel-Zeiten.",
    imp_replace: "durch Excel ersetzen",
    imp_replace_all: "alle ersetzen",
    imp_existing_times: "Vorhanden",
    imp_file_times: "Excel",
    imp_issues_hint: "Diese Zeilen werden nicht übernommen. Tippe auf den Tag, um die Zeit nachzutragen.",
    imp_row: "Zeile {row}",
    imp_issue_missing_start: "Ende {text} ohne Start",
    imp_issue_missing_end: "Start {text} ohne Ende",
    imp_issue_no_date: "kein Datum erkannt {text}",
    imp_issue_bad_time: "Uhrzeit nicht lesbar: {text}",
    imp_issue_unknown_kind: "weder Start noch Ende: {text}",
    imp_issue_too_long: "Ende vor dem Beginn oder zu lang: {text}",
    imp_issue_empty: "Beginn und Ende sind gleich: {text}",
    imp_issue_overlap: "überschneidet eine andere Zeile: {text}",
    imp_issue_bad_break: "Pause nicht lesbar oder zu lang: {text}",
    imp_trips: "Dienstreisen",
    imp_trips_hint:
      "Übernommen wird nur die Arbeitszeit. Für die Verpflegungspauschale fehlen Abfahrt und Rückkehr: Tippe auf den Tag, um die Reise nachzutragen.",
    imp_all_days: "Alle Tage",
    imp_status_new: "neu",
    imp_status_existing: "vorhanden",
    imp_status_conflict: "abweichend",
    imp_status_running: "läuft",
    imp_retroactive: "Der Import ändert Saldo und Steuerwerte dieser Tage rückwirkend.",
    imp_apply: "Importieren (Tage: {n})",
    imp_done: "Importiert. Tage: {days}, Sitzungen: {sessions}.",
    imp_done_replaced: "Ersetzte Sitzungen: {n}.",
    imp_undo: "Rückgängig",
    imp_undo_confirm:
      "Import „{file}“ zurücknehmen? Die importierten Zeiten werden entfernt, ersetzte wiederhergestellt.",
    imp_undone: "Zurückgenommen. Entfernte Sitzungen: {removed}, wiederhergestellt: {restored}.",
    imp_undone_changed: "Seit dem Import geändert und nicht entfernt: {n}.",
    imp_undone_blocked: "Nicht wiederhergestellt, weil die Zeit belegt ist: {n}.",
    imp_history: "Letzte Importe",
    imp_history_item: "Tage: {days}, Sitzungen: {sessions}",
    imp_history_undone: "zurückgenommen",
    imp_err_too_large: "Die Datei ist zu groß.",
    imp_err_too_many_rows: "Die Tabelle hat zu viele Zeilen.",
    imp_err_not_xlsx: "Das ist keine lesbare Excel-Datei. Speichere sie als „Excel-Arbeitsmappe (.xlsx)“.",
    imp_err_old_or_protected:
      "Altes Excel-Format (.xls) oder Datei mit Kennwort. Speichere sie ohne Kennwort als „Excel-Arbeitsmappe (.xlsx)“.",
    imp_err_no_sheet: "Die Datei enthält kein sichtbares Tabellenblatt.",
    imp_err_upload_expired: "Die Datei ist nicht mehr im Speicher. Bitte wähle sie noch einmal.",
    imp_err_unknown_import: "Dieser Import wurde schon zurückgenommen.",
    imp_err_upload: "Hochladen fehlgeschlagen ({status}).",
    saved: "Gespeichert.",
    loading: "Lädt …",
    tax: "Steuer",
    trips: "Fahrten mit Dienstwagen",
    remaining: "noch {n} bis {limit}",
    limit_reached: "Grenze von {limit} Fahrten erreicht",
    days: "Tage",
    amounts: "Beträge",
    home_office_days: "Homeoffice",
    office_days: "Büro",
    business_trip_days: "Dienstreise",
    vacation_days: "Urlaub",
    sick_days: "Krank",
    home_office_allowance: "Homeoffice-Pauschale",
    commute_allowance: "Entfernungspauschale",
    flat_rate_value: "0,03 % bis heute",
    flat_rate_year: "0,03 % ganzes Jahr",
    single_trip_value: "0,002 % je Fahrt",
    difference: "Vorteil Einzelbewertung",
    disclaimer:
      "Hilfe für die Steuererklärung, keine Steuerberatung. Die Integration ist kein Fahrtenbuch.",
    missing: "Entität für {key} nicht gefunden oder deaktiviert.",
    settings: "Einstellungen",
    frequent: "Häufig",
    on: "an",
    off: "aus",
    choose: "– auswählen –",
    add_entity: "+ Entität hinzufügen",
    read_only: "Nur Administratoren können Einstellungen ändern.",
    options_hint:
      "Dieselben Einstellungen gibt es auch unter Einstellungen → Geräte & Dienste → Arbeitszeit & Steuer → Konfigurieren.",
    target_today: "Soll heute erreicht um {time}",
    presence: "Anwesenheit mit Pause {time}",
    break_incl: "inkl. {n} min Pause",
    laptop_now: "Jetzt: „{state}“ seit {time}",
    zone_missing: "Zone nicht gefunden.",
    no_holiday_source:
      "Weder Feiertagskalender noch Workday-Sensor gewählt: Feiertage zählen mit vollem Soll ins Minus.",
    custom_day: "TT.MM.",
    add_value: "Hinzufügen",
    in_zone: "Die Person ist gerade in der Zone.",
    not_in_zone: "Die Person ist gerade nicht in der Zone („{state}“).",
    calendar_found: "Kalender gefunden.",
    calendar_missing: "Kalender nicht gefunden.",
    test_send: "Test senden",
    test_sent: "Testnachricht an {service} gesendet.",
    no_notify_service: "Erst einen Dienst der Companion-App eintragen.",
    open_dashboard: "Dashboard öffnen",
    tax_years: "Steuerjahre",
    custom: "angepasst",
    default: "Standard",
    default_value: "Standard: {value}",
    reset_default: "Auf Standard zurücksetzen",
    add_year: "Jahr hinzufügen",
    year_invalid: "Bitte ein Jahr zwischen 2020 und 2100 eingeben.",
    no_change: "Keine Änderung.",
    not_loaded: "Arbeitszeit & Steuer ist nicht geladen.",
    trip: "Dienstreise",
    trip_running: "unterwegs seit {start}",
    one_day: "eintägig",
    multi_day: "mehrtägig",
    add_trip: "Dienstreise nachtragen",
    trip_departure: "Abfahrt",
    trip_return: "Rückkehr",
    trip_return_open: "Rückkehr (leer = läuft weiter)",
    overnight: "Übernachtung",
    overnight_auto: "Automatisch",
    overnight_no: "Nein (über Nacht ohne Übernachtung)",
    meals: "Gestellte Mahlzeiten",
    meal_f: "Frühstück",
    meal_m: "Mittag",
    meal_a: "Abend",
    reimbursed: "Erstattet (€)",
    reimbursed_auto: "laut Einstellung",
    note: "Notiz (z. B. Ziel)",
    trip_this_day: "An diesem Tag: {text}",
    trip_no_allowance: "keine Pauschale",
    trip_total: "Reise: {net} nach Kürzung, erstattet {reimbursed}, absetzbar {deductible}",
    confirm_remove_trip: "Dienstreise {range} entfernen? Das Original bleibt im Protokoll.",
    confirm_discard_trip: "Laufende Dienstreise seit {start} verwerfen?",
    trip_hint:
      "Abwesenheit von zu Hause für die Verpflegungspauschalen; die Arbeitszeit steht in den Sitzungen.",
    travel: "Dienstreisen",
    business_trips: "Reisen",
    trips_split: "{single} eintägig · {multi} mehrtägig",
    meal_allowance: "Verpflegungspauschalen",
    meal_cut: "Kürzung für Mahlzeiten",
    meal_reimbursed: "vom Arbeitgeber erstattet",
    meal_deductible: "absetzbar",
    trip_open_since: "Laufende Reise seit {start}",
    trip_expired: "Dreimonatsfrist abgelaufen, keine Pauschale",
    trip_places: "Ort je Tag",
    trip_place_all: "Ort (alle Tage)",
    place_for_all: "Für alle Tage übernehmen",
    place_hint:
      "Für die Dreimonatsfrist. Mehrere Kunden in einer Stadt so trennen: „Hamburg – Kunde A“.",
    unlimited: "Dreimonatsfrist gilt für diese Reise nicht",
    unlimited_short: "ohne Dreimonatsfrist",
    limit: "Dreimonatsfrist {place}",
    limit_until: "bis {date}",
    limit_over: "abgelaufen am {date}",
    limit_restart: "Neue Frist bei einem Einsatz ab {date}, wenn du bis dahin nicht dort bist.",
    limit_days: "Tage ohne Pauschale (Dreimonatsfrist)",
  },
  en: {
    title: "Working time",
    running: "Clocked in",
    not_running: "Not clocked in",
    since: "since",
    today: "Today",
    target_at: "Target reached",
    target_done: "reached",
    saldo_week: "Balance week",
    sessions: "Sessions",
    car: "Company car at the office",
    arrival: "Arrival",
    departure: "Departure",
    forgotten: "Forgot to clock out?",
    overridden: "It was entered as {old}; because of the sessions the day counts as {new}.",
    stop: "Done for today",
    day_line: "Day",
    entered: "set",
    change: "Change",
    homeoffice: "Home office",
    office: "Office",
    business_trip: "Business trip",
    vacation: "Vacation",
    sick: "Sick",
    free: "Free",
    free_flex: "Free (flexitime, reduces the balance)",
    automatic: "Automatic",
    suggestions: "Suggestions",
    no_suggestions: "No open suggestions.",
    ok: "OK",
    correction: "Correct",
    tab_sessions: "Sessions",
    tab_day_type: "Day type",
    tab_export: "Export",
    tab_import: "Import",
    date: "Date",
    start: "Start",
    end: "End",
    location: "Location",
    reason: "Reason (optional)",
    duration: "Duration (min)",
    break: "Break",
    running_short: "running",
    no_entries: "No sessions on this day.",
    add_session: "Add session",
    add_break: "Add break",
    edit: "Edit",
    remove: "Remove",
    discard: "Discard",
    save: "Save",
    cancel: "Cancel",
    confirm_remove: "Remove the session {range}? The original stays in the journal.",
    confirm_discard:
      "Discard the running session since {start}? It counts as no working time; the end actions run.",
    confirm_remove_break: "Remove the break {range}?",
    net: "Net",
    gross: "Gross",
    breaks: "Breaks",
    target: "Target",
    day_type: "Day type",
    company_car: "Company car used",
    yes: "Yes",
    no: "No",
    current: "current",
    holiday: "Holiday",
    from: "From",
    to: "To",
    export: "Export",
    exported: "Saved:",
    imp_intro:
      "Take over working times from an Excel file (.xlsx). You see a preview before anything is saved.",
    imp_choose: "Choose Excel file",
    imp_other_file: "Other file",
    imp_reading: "Reading the file …",
    imp_sheet: "Worksheet",
    imp_columns: "Columns",
    imp_columns_missing: "Please assign these columns: {roles}. The integration remembers it.",
    imp_header_row: "Row with the headers (0 = none)",
    imp_column: "Column {letter}",
    imp_example: "e.g. {value}",
    imp_role_: "do not use",
    imp_role_kind: "Start or end",
    imp_role_date: "Date (also with time)",
    imp_role_time: "Time",
    imp_role_start: "Start",
    imp_role_end: "End",
    imp_role_break: "Break",
    imp_role_location: "Location",
    imp_role_note: "Note",
    imp_places: "Locations",
    imp_place_none: "not specified",
    imp_place_choose: "please choose",
    imp_place_skip: "do not import",
    imp_preview: "Preview",
    imp_nothing: "No working times found. Check the worksheet and the columns.",
    imp_n_new: "New days",
    imp_n_existing: "Already present",
    imp_n_conflict: "Present with other times",
    imp_n_running: "Running right now, left out",
    imp_n_issues: "Unreadable rows",
    imp_n_unassigned: "Sessions without an assigned location",
    imp_n_skipped: "Sessions left out (location)",
    imp_n_future: "Sessions in the future, left out",
    imp_n_without_times: "Rows without times",
    imp_n_repeated: "Repeated rows",
    imp_conflicts_hint: "These days stay as they are unless you replace them with the Excel times.",
    imp_replace: "replace with Excel",
    imp_replace_all: "replace all",
    imp_existing_times: "Present",
    imp_file_times: "Excel",
    imp_issues_hint: "These rows are not imported. Tap the day to enter the time yourself.",
    imp_row: "Row {row}",
    imp_issue_missing_start: "End {text} without a start",
    imp_issue_missing_end: "Start {text} without an end",
    imp_issue_no_date: "no date found {text}",
    imp_issue_bad_time: "unreadable time: {text}",
    imp_issue_unknown_kind: "neither start nor end: {text}",
    imp_issue_too_long: "end before start or too long: {text}",
    imp_issue_empty: "start and end are the same: {text}",
    imp_issue_overlap: "overlaps another row: {text}",
    imp_issue_bad_break: "break unreadable or too long: {text}",
    imp_trips: "Business trips",
    imp_trips_hint:
      "Only the working time is imported. The meal allowance needs departure and return: tap the day to add the trip.",
    imp_all_days: "All days",
    imp_status_new: "new",
    imp_status_existing: "present",
    imp_status_conflict: "different",
    imp_status_running: "running",
    imp_retroactive: "The import changes the balance and tax values of these days retroactively.",
    imp_apply: "Import (days: {n})",
    imp_done: "Imported. Days: {days}, sessions: {sessions}.",
    imp_done_replaced: "Replaced sessions: {n}.",
    imp_undo: "Undo",
    imp_undo_confirm:
      "Take back the import “{file}”? The imported times are removed, replaced ones are restored.",
    imp_undone: "Taken back. Removed sessions: {removed}, restored: {restored}.",
    imp_undone_changed: "Changed since the import and not removed: {n}.",
    imp_undone_blocked: "Not restored because the time is taken: {n}.",
    imp_history: "Recent imports",
    imp_history_item: "Days: {days}, sessions: {sessions}",
    imp_history_undone: "taken back",
    imp_err_too_large: "The file is too large.",
    imp_err_too_many_rows: "The table has too many rows.",
    imp_err_not_xlsx: "This is not a readable Excel file. Save it as “Excel workbook (.xlsx)”.",
    imp_err_old_or_protected:
      "Old Excel format (.xls) or a file with a password. Save it without a password as “Excel workbook (.xlsx)”.",
    imp_err_no_sheet: "The file has no visible worksheet.",
    imp_err_upload_expired: "The file is no longer in memory. Please choose it again.",
    imp_err_unknown_import: "This import has already been taken back.",
    imp_err_upload: "Upload failed ({status}).",
    saved: "Saved.",
    loading: "Loading …",
    tax: "Tax",
    trips: "Trips with company car",
    remaining: "{n} left up to {limit}",
    limit_reached: "Limit of {limit} trips reached",
    days: "Days",
    amounts: "Amounts",
    home_office_days: "Home office",
    office_days: "Office",
    business_trip_days: "Business trip",
    vacation_days: "Vacation",
    sick_days: "Sick",
    home_office_allowance: "Home office allowance",
    commute_allowance: "Commuting allowance",
    flat_rate_value: "0.03 % to date",
    flat_rate_year: "0.03 % full year",
    single_trip_value: "0.002 % per trip",
    difference: "Advantage single valuation",
    disclaimer:
      "An aid for the tax return, not tax advice. The integration is not a logbook.",
    missing: "Entity for {key} not found or disabled.",
    settings: "Settings",
    frequent: "Frequently used",
    on: "on",
    off: "off",
    choose: "– select –",
    add_entity: "+ Add entity",
    read_only: "Only administrators can change settings.",
    options_hint:
      "The same settings are in Settings → Devices & services → Arbeitszeit & Steuer → Configure.",
    target_today: "Today's target reached at {time}",
    presence: "Presence including break {time}",
    break_incl: "incl. {n} min break",
    laptop_now: "Now: \"{state}\" since {time}",
    zone_missing: "Zone not found.",
    no_holiday_source:
      "Neither a holiday calendar nor a workday sensor is set: public holidays reduce the balance.",
    custom_day: "DD.MM.",
    add_value: "Add",
    in_zone: "The person is in the zone right now.",
    not_in_zone: "The person is not in the zone right now (\"{state}\").",
    calendar_found: "Calendar found.",
    calendar_missing: "Calendar not found.",
    test_send: "Send test",
    test_sent: "Test message sent to {service}.",
    no_notify_service: "Enter a notify service of the companion app first.",
    open_dashboard: "Open dashboard",
    tax_years: "Tax years",
    custom: "customised",
    default: "default",
    default_value: "Default: {value}",
    reset_default: "Reset to default",
    add_year: "Add year",
    year_invalid: "Please enter a year between 2020 and 2100.",
    no_change: "No change.",
    not_loaded: "Arbeitszeit & Steuer is not loaded.",
    trip: "Business trip",
    trip_running: "away since {start}",
    one_day: "one-day",
    multi_day: "multi-day",
    add_trip: "Add business trip",
    trip_departure: "Departure",
    trip_return: "Return",
    trip_return_open: "Return (empty = still away)",
    overnight: "Overnight stay",
    overnight_auto: "Automatic",
    overnight_no: "No (overnight without a stay)",
    meals: "Provided meals",
    meal_f: "Breakfast",
    meal_m: "Lunch",
    meal_a: "Dinner",
    reimbursed: "Reimbursed (€)",
    reimbursed_auto: "as set",
    note: "Note (e.g. destination)",
    trip_this_day: "On this day: {text}",
    trip_no_allowance: "no allowance",
    trip_total: "Trip: {net} after cuts, reimbursed {reimbursed}, deductible {deductible}",
    confirm_remove_trip: "Remove the business trip {range}? The original stays in the journal.",
    confirm_discard_trip: "Discard the running business trip since {start}?",
    trip_hint:
      "Time away from home for the meal allowances; the working time is in the sessions.",
    travel: "Business trips",
    business_trips: "Trips",
    trips_split: "{single} one-day · {multi} multi-day",
    meal_allowance: "Meal allowances",
    meal_cut: "Cut for meals",
    meal_reimbursed: "reimbursed by the employer",
    meal_deductible: "deductible",
    trip_open_since: "Running trip since {start}",
    trip_expired: "three-month limit reached, no allowance",
    trip_places: "Place per day",
    trip_place_all: "Place (all days)",
    place_for_all: "Use for all days",
    place_hint:
      "For the three-month limit. Tell customers in one town apart: “Hamburg – customer A”.",
    unlimited: "The three-month limit does not apply to this trip",
    unlimited_short: "without three-month limit",
    limit: "Three-month limit {place}",
    limit_until: "until {date}",
    limit_over: "ended on {date}",
    limit_restart: "A new period begins with work there from {date} on, if you are not there before.",
    limit_days: "Days without allowance (three-month limit)",
  },
};

// English button labels of the suggestions (the backend sends German titles)
const ANSWER_LABELS_EN = {
  confirm: "Confirm",
  minus_5: "−5 min",
  plus_5: "+5 min",
  time: "Other time …",
  other_location: "Other location",
  ignore: "Ignore",
  pause: "Break",
  finished: "Done for today",
  stop_now: "End now",
  no_car: "Without company car (bike)",
  cancel: "Cancel",
  ranges: "Correct times …",
  homeoffice: "Home office",
  office: "Office",
  business_trip: "Business trip",
};

function language(hass) {
  const lang = (hass?.locale?.language || hass?.language || "en").toLowerCase();
  return lang.startsWith("de") ? "de" : "en";
}

function tr(hass, key, values = {}) {
  const table = STRINGS[language(hass)];
  let text = table[key] ?? STRINGS.en[key] ?? key;
  for (const [name, value] of Object.entries(values)) {
    text = text.replaceAll(`{${name}}`, value);
  }
  return text;
}

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------
function numberLocale(hass) {
  return hass?.locale?.language || hass?.language || "en";
}

function timeZone(hass) {
  return hass?.locale?.time_zone === "local" ? undefined : hass?.config?.time_zone;
}

function fmtClock(hass, iso) {
  if (!iso || iso === "unknown" || iso === "unavailable") return "–";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "–";
  return new Intl.DateTimeFormat(numberLocale(hass), {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: timeZone(hass),
  }).format(date);
}

/** HH:MM of a local ISO string from the backend (already in server time). */
function localClock(iso) {
  return iso ? iso.slice(11, 16) : "";
}

/** "02.03. 07:00" of a local ISO string from the backend. */
function localDayClock(iso) {
  return iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}. ${iso.slice(11, 16)}` : "";
}

/** "YYYY-MM-DDTHH:MM" for an input of type datetime-local. */
function localInput(iso) {
  return iso ? iso.slice(0, 16) : "";
}

const MEALS = ["f", "m", "a"];

function fmtNumber(hass, value, digits = 1, sign = false) {
  const number = Number(value);
  if (value === null || value === undefined || Number.isNaN(number)) return "–";
  return new Intl.NumberFormat(numberLocale(hass), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    signDisplay: sign ? "exceptZero" : "auto",
  }).format(number);
}

function fmtHours(hass, state, sign = false) {
  if (!state || state.state === "unknown" || state.state === "unavailable") return "–";
  return `${fmtNumber(hass, state.state, 1, sign)} h`;
}

function fmtMinutes(minutes) {
  const value = Math.round(Number(minutes) || 0);
  const sign = value < 0 ? "−" : "";
  const abs = Math.abs(value);
  return `${sign}${Math.floor(abs / 60)}:${String(abs % 60).padStart(2, "0")} h`;
}

function fmtEuro(hass, value) {
  const number = Number(value);
  if (value === null || value === undefined || Number.isNaN(number)) return "–";
  return new Intl.NumberFormat(numberLocale(hass), {
    style: "currency",
    currency: "EUR",
  }).format(number);
}

function todayIso(hass) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: hass?.config?.time_zone,
  }).format(new Date());
  return parts;
}

function shiftDate(iso, days) {
  const date = new Date(`${iso}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function fmtDate(hass, iso) {
  const date = new Date(`${iso}T12:00:00Z`);
  return new Intl.DateTimeFormat(numberLocale(hass), {
    weekday: "short",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

// ---------------------------------------------------------------------------
// Entity resolution (one subscription per connection)
// ---------------------------------------------------------------------------
class EntityResolver {
  constructor(hass) {
    this.map = null;
    this.loaded = false;
    this.error = null;
    this.listeners = new Set();
    this._subscribe(hass);
  }

  async _subscribe(hass) {
    try {
      this._unsub = await hass.connection.subscribeMessage(
        (message) => {
          this.map = message.entities || {};
          this.loaded = Boolean(message.entry_id);
          this._notify();
        },
        { type: `${DOMAIN}/subscribe_entities` }
      );
    } catch (err) {
      this.error = err;
      this.map = {};
      this._notify();
    }
  }

  _notify() {
    for (const listener of this.listeners) listener();
  }

  entityId(key) {
    return this.map?.[key] ?? null;
  }
}

const RESOLVERS = new WeakMap();

function resolverFor(hass) {
  const connection = hass.connection;
  let resolver = RESOLVERS.get(connection);
  if (!resolver) {
    resolver = new EntityResolver(hass);
    RESOLVERS.set(connection, resolver);
  }
  return resolver;
}

/** Replace "@key" strings in a card config by entity ids. */
function resolveConfig(value, resolver, missing) {
  if (typeof value === "string") {
    const match = /^@([a-z0-9_]+(?:\.[a-z0-9_]+)?)$/.exec(value);
    if (!match) return value;
    const entityId = resolver.entityId(match[1]);
    if (!entityId) missing.push(match[1]);
    return entityId ?? value;
  }
  if (Array.isArray(value)) return value.map((item) => resolveConfig(item, resolver, missing));
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([k, v]) => [k, resolveConfig(v, resolver, missing)])
    );
  }
  return value;
}

async function callService(hass, service, data, returnResponse = false) {
  const message = {
    type: "call_service",
    domain: DOMAIN,
    service,
    service_data: data,
  };
  if (returnResponse) message.return_response = true;
  const result = await hass.callWS(message);
  return result?.response;
}

function errorText(err) {
  return err?.message || err?.error?.message || String(err);
}

function fire(node, type, detail) {
  node.dispatchEvent(new CustomEvent(type, { detail, bubbles: true, composed: true }));
}

const BASE_STYLE = `
  :host { display: block; }
  :host([hidden]) { display: none; }
  ha-card { padding: 16px; height: 100%; box-sizing: border-box; }
  .header { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
  .header .name { font-size: 1.2em; font-weight: 500; flex: 1; }
  .chip { border-radius: 16px; padding: 2px 10px; font-size: 0.85em;
    background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .chip.on { background: var(--success-color, #43a047); color: var(--text-primary-color, #fff); }
  .muted { color: var(--secondary-text-color); font-size: 0.9em; }
  .warning { color: var(--warning-color, #ffa600); }
  .error { color: var(--error-color, #db4437); margin-top: 8px; }
  .row { display: flex; align-items: center; gap: 8px; padding: 6px 0;
    border-bottom: 1px solid var(--divider-color); }
  .row:last-child { border-bottom: none; }
  .row .grow { flex: 1; min-width: 0; }
  .row .value { font-variant-numeric: tabular-nums; }
  .clickable { cursor: pointer; }
  .buttons { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  button { font: inherit; border-radius: 18px; padding: 6px 14px; cursor: pointer;
    border: 1px solid var(--divider-color); background: var(--card-background-color);
    color: var(--primary-text-color); display: inline-flex; align-items: center; gap: 6px; }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff);
    border-color: var(--primary-color); }
  button.danger { color: var(--error-color, #db4437); border-color: var(--error-color, #db4437); }
  button.icon { border: none; padding: 4px; border-radius: 50%; background: none; }
  button:disabled { opacity: 0.5; cursor: default; }
  button ha-icon { --mdc-icon-size: 18px; }
  input, select { font: inherit; padding: 6px 8px; border-radius: 6px;
    border: 1px solid var(--divider-color); background: var(--card-background-color);
    color: var(--primary-text-color); box-sizing: border-box; }
  label { display: flex; flex-direction: column; gap: 4px; font-size: 0.85em;
    color: var(--secondary-text-color); }
  .form { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
    gap: 8px; margin: 8px 0; padding: 8px; border-radius: 8px;
    background: var(--secondary-background-color); }
  .form .wide { grid-column: 1 / -1; }
  .form .datetime { grid-column: span 2; }
  .form .buttons { grid-column: 1 / -1; margin-top: 0; }
`;

// ---------------------------------------------------------------------------
// Base class of the own cards
// ---------------------------------------------------------------------------
class ArbeitszeitBaseCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._onMap = () => this._mapChanged();
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._configChanged();
    this._schedule();
  }

  _configChanged() {}

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (!this._resolver) {
      this._resolver = resolverFor(hass);
      this._resolver.listeners.add(this._onMap);
    }
    if (this._needsRender(old, hass)) this._schedule();
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this._resolver?.listeners.add(this._onMap);
    this._schedule();
  }

  disconnectedCallback() {
    this._resolver?.listeners.delete(this._onMap);
  }

  _mapChanged() {
    this._schedule();
  }

  /** Keys whose states are shown (render on change). */
  _keys() {
    return [];
  }

  _needsRender(old, hass) {
    if (!old || old.locale !== hass.locale || old.language !== hass.language) return true;
    return this._keys().some((key) => {
      const entityId = this.entityId(key);
      return entityId && old.states[entityId] !== hass.states[entityId];
    });
  }

  entityId(key) {
    return this._resolver?.entityId(key) ?? null;
  }

  stateOf(key) {
    const entityId = this.entityId(key);
    return entityId ? this._hass?.states[entityId] : undefined;
  }

  t(key, values) {
    return tr(this._hass, key, values);
  }

  _schedule() {
    if (this._scheduled) return;
    this._scheduled = true;
    queueMicrotask(() => {
      this._scheduled = false;
      if (this._hass && this._config && this._resolver?.map) this._render();
    });
  }

  _render() {}

  _moreInfo(key) {
    const entityId = this.entityId(key);
    if (entityId) fire(this, "hass-more-info", { entityId });
  }

  _setVisible(visible) {
    const hidden = !visible && !this.editMode && !this.preview;
    if (this.hidden !== hidden) {
      this.hidden = hidden;
      fire(this, "card-visibility-changed", { value: !hidden });
    }
  }

  getCardSize() {
    return 3;
  }
}

// ---------------------------------------------------------------------------
// Wrapper for standard cards: "@key" → entity id
// ---------------------------------------------------------------------------
let helpersPromise;
function cardHelpers() {
  if (!helpersPromise && window.loadCardHelpers) helpersPromise = window.loadCardHelpers();
  return helpersPromise;
}

const DEFAULT_GRID = {
  tile: { columns: 6, rows: 1 },
  gauge: { columns: 6, rows: 2 },
  "statistics-graph": { columns: 12, rows: 5 },
  history_graph: { columns: 12, rows: 4 },
  heading: { columns: "full", rows: 1 },
};

class ArbeitszeitEntityCard extends HTMLElement {
  constructor() {
    super();
    this._onMap = () => this._build();
  }

  static getStubConfig() {
    return { card: { type: "tile", entity: "@work_today" } };
  }

  setConfig(config) {
    if (!config || typeof config.card !== "object" || !config.card.type) {
      throw new Error("card: { type: …, entity: '@work_today' } is required");
    }
    this._config = config;
    this._signature = null;
    this._build();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._resolver) {
      this._resolver = resolverFor(hass);
      this._resolver.listeners.add(this._onMap);
    }
    if (this._child) this._child.hass = hass;
    else this._build();
  }

  connectedCallback() {
    this.style.display = this._hiddenByMissing ? "none" : "contents";
    this._resolver?.listeners.add(this._onMap);
  }

  disconnectedCallback() {
    this._resolver?.listeners.delete(this._onMap);
  }

  getCardSize() {
    return this._child?.getCardSize ? this._child.getCardSize() : 1;
  }

  getGridOptions() {
    if (this._child?.getGridOptions) return this._child.getGridOptions();
    return DEFAULT_GRID[this._config?.card?.type] || { columns: 6 };
  }

  async _build() {
    if (!this._config || !this._hass || !this._resolver?.map) return;
    const missing = [];
    const config = resolveConfig(this._config.card, this._resolver, missing);
    const signature = JSON.stringify(config);
    if (signature === this._signature) return;
    this._signature = signature;

    if (missing.length) {
      this._child = null;
      this.replaceChildren();
      const show = this.editMode || this.preview;
      this._hiddenByMissing = !show;
      this.style.display = show ? "block" : "none";
      if (show) {
        const card = document.createElement("ha-card");
        card.style.padding = "12px";
        card.textContent = tr(this._hass, "missing", { key: `@${missing.join(", @")}` });
        this.append(card);
      }
      fire(this, "card-visibility-changed", { value: show });
      return;
    }
    this._hiddenByMissing = false;
    this.style.display = "contents";

    const helpers = await cardHelpers();
    if (signature !== this._signature) return; // changed while loading
    let child;
    if (helpers) {
      child = helpers.createCardElement(config);
    } else {
      child = document.createElement(`hui-${config.type}-card`);
      child.setConfig?.(config);
    }
    child.hass = this._hass;
    child.addEventListener(
      "ll-rebuild",
      (ev) => {
        ev.stopPropagation();
        this._signature = null;
        this._build();
      },
      { once: true }
    );
    this._child = child;
    this.replaceChildren(child);
    fire(this, "card-visibility-changed", { value: true });
  }
}

// ---------------------------------------------------------------------------
// Status card
// ---------------------------------------------------------------------------
class ArbeitszeitStatusCard extends ArbeitszeitBaseCard {
  static getStubConfig() {
    return {};
  }

  _keys() {
    return [
      "work_active",
      "current_session",
      "work_today",
      "target_reached",
      "saldo_week",
      "forgotten",
      "workday_today",
      "today_mode",
      "day_type_today",
    ];
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _render() {
    const current = this.stateOf("current_session");
    const today = this.stateOf("work_today");
    const target = this.stateOf("target_reached");
    const saldo = this.stateOf("saldo_week");
    const forgotten = this.stateOf("forgotten");
    if (!this._resolver.loaded && !today) {
      this.shadowRoot.innerHTML = `<style>${BASE_STYLE}</style>
        <ha-card><div class="muted">${esc(this.t("not_loaded"))}</div></ha-card>`;
      return;
    }
    const running = current && current.state && !["unknown", "unavailable"].includes(current.state);
    const location = running ? current.attributes.ort : null;
    const attrs = today?.attributes || {};
    const targetAttrs = target?.attributes || {};
    const targetText = targetAttrs.erreicht
      ? `✓ ${fmtClock(this._hass, target.state)}`
      : fmtClock(this._hass, target?.state);
    const chip = running
      ? `<span class="chip on">${esc(this.t(location))} ${esc(this.t("since"))} ${esc(
          fmtClock(this._hass, current.state)
        )}</span>`
      : `<span class="chip">${esc(this.t("not_running"))}</span>`;

    const lines = [];
    const dayType = this.stateOf("day_type_today");
    if (dayType && DAY_TYPES.includes(dayType.state)) {
      const set = dayType.attributes.gesetzt;
      const name = this.stateOf("workday_today")?.attributes.feiertag;
      const text = this.t(dayType.state) +
        (dayType.state === "holiday" && name ? `: ${name}` : "");
      const value = DAY_TYPES.includes(set)
        ? `${this.t(set)} (${this.t("entered")})`
        : `${this.t("automatic")} (${text})`;
      lines.push(`<div><b>${esc(this.t("day_line"))}:</b> ${esc(value)} ·
        <a href="#" data-day-type>${esc(this.t("change"))}</a></div>`);
    }
    if (attrs.sitzungen_text) {
      lines.push(`<div><b>${esc(this.t("sessions"))}:</b> ${esc(attrs.sitzungen_text)}</div>`);
    }
    if (attrs.dienstwagen_ankunft || attrs.dienstwagen_abfahrt) {
      lines.push(
        `<div><b>${esc(this.t("car"))}:</b> ${esc(this.t("arrival"))} ${esc(
          attrs.dienstwagen_ankunft || "–"
        )} · ${esc(this.t("departure"))} ${esc(attrs.dienstwagen_abfahrt || "–")}</div>`
      );
    }
    if (attrs.ueberschriebener_tagestyp) {
      lines.push(
        `<div class="warning">⚠ ${esc(
          this.t("overridden", {
            old: this.t(attrs.ueberschriebener_tagestyp),
            new: this.t(attrs.tagestyp),
          })
        )}</div>`
      );
    }
    if (forgotten?.state === "on") {
      lines.push(`<div class="warning">⚠ ${esc(this.t("forgotten"))}</div>`);
    }

    const mode = this.stateOf("today_mode");
    // "Heute" is "free" on a holiday; the button says what the day is
    const holiday = dayType?.state === "holiday" && mode?.state === "free";
    const absences = mode
      ? `<div class="buttons">
          ${ABSENCES.map((key) => {
            const active = key === mode.state;
            const type = active && holiday ? "holiday" : key;
            const title = key === "free" && !active ? this.t("free_flex") : "";
            return `<button data-absence="${key}" class="${active ? "primary" : ""}"
              title="${esc(title)}" ${active ? "disabled" : ""}>
              <ha-icon icon="${ABSENCE_ICONS[type]}"></ha-icon>${esc(this.t(type))}</button>`;
          }).join("")}
        </div>`
      : "";
    const buttons =
      this._config.show_buttons === false
        ? ""
        : `<div class="buttons">
          ${LOCATIONS.map(
            (loc) => `<button data-start="${loc}" class="${loc === location ? "primary" : ""}"
              ${loc === location ? "disabled" : ""}>
              <ha-icon icon="${LOCATION_ICONS[loc]}"></ha-icon>${esc(this.t(loc))}</button>`
          ).join("")}
          <button data-stop ${running ? "" : "disabled"}>
            <ha-icon icon="mdi:stop-circle-outline"></ha-icon>${esc(this.t("stop"))}</button>
        </div>${absences}`;

    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}
        .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
        .stat { text-align: center; padding: 8px; border-radius: 8px;
          background: var(--secondary-background-color); cursor: pointer; }
        .stat .big { font-size: 1.5em; font-weight: 500; font-variant-numeric: tabular-nums; }
        .lines { margin-top: 12px; display: grid; gap: 4px; }
        .lines a { color: var(--primary-color); }
        .buttons + .buttons { margin-top: 8px; }
      </style>
      <ha-card>
        <div class="header">
          <ha-icon icon="mdi:briefcase-clock"></ha-icon>
          <span class="name">${esc(this._config.title || this.t("title"))}</span>
          ${chip}
        </div>
        <div class="stats">
          <div class="stat" data-info="work_today">
            <div class="big">${esc(fmtHours(this._hass, today))}</div>
            <div class="muted">${esc(this.t("today"))}</div></div>
          <div class="stat" data-info="target_reached">
            <div class="big">${esc(targetText)}</div>
            <div class="muted">${esc(this.t("target_at"))}</div></div>
          <div class="stat" data-info="saldo_week">
            <div class="big">${esc(fmtHours(this._hass, saldo, true))}</div>
            <div class="muted">${esc(this.t("saldo_week"))}</div></div>
        </div>
        ${lines.length ? `<div class="lines muted">${lines.join("")}</div>` : ""}
        ${buttons}
        <div class="error" hidden></div>
      </ha-card>`;

    this.shadowRoot.querySelectorAll("[data-info]").forEach((node) =>
      node.addEventListener("click", () => this._moreInfo(node.dataset.info))
    );
    // Locations go through the select "Heute" as well: starting work resets
    // a vacation/sick/free day set by hand (fallback: the start action)
    this.shadowRoot.querySelectorAll("[data-start]").forEach((node) =>
      node.addEventListener("click", () =>
        mode
          ? this._choose(node.dataset.start)
          : this._call("start", { ort: node.dataset.start })
      )
    );
    this.shadowRoot
      .querySelector("[data-stop]")
      ?.addEventListener("click", () => this._call("stop", {}));
    // vacation/sick/free through the select "Heute" (ends a running session)
    this.shadowRoot.querySelectorAll("[data-absence]").forEach((node) =>
      node.addEventListener("click", () => this._choose(node.dataset.absence))
    );
    this.shadowRoot.querySelector("[data-day-type]")?.addEventListener("click", (ev) => {
      ev.preventDefault();
      this._moreInfo("day_type_today");
    });
  }

  _choose(option) {
    return this._call(
      "select_option",
      { entity_id: this.entityId("today_mode"), option },
      "select"
    );
  }

  async _call(service, data, domain = DOMAIN) {
    const error = this.shadowRoot.querySelector(".error");
    try {
      if (domain === DOMAIN) await callService(this._hass, service, data);
      else await this._hass.callWS({ type: "call_service", domain, service, service_data: data });
      if (error) error.hidden = true;
    } catch (err) {
      if (error) {
        error.textContent = errorText(err);
        error.hidden = false;
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Suggestions card
// ---------------------------------------------------------------------------
class ArbeitszeitSuggestionsCard extends ArbeitszeitBaseCard {
  static getStubConfig() {
    return {};
  }

  constructor() {
    super();
    this._input = null; // {id, answer}
    this._error = null;
  }

  _keys() {
    return ["open_suggestions"];
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _label(answer) {
    if (language(this._hass) === "de") return answer.titel;
    const base = ANSWER_LABELS_EN[answer.antwort] || answer.titel;
    if (answer.antwort === "confirm") {
      const time = /\((\d{1,2}:\d{2})\)/.exec(answer.titel || "");
      return time ? `${base} (${time[1]})` : base;
    }
    return base;
  }

  _render() {
    const state = this.stateOf("open_suggestions");
    const items = [...(state?.attributes?.vorschlaege || [])].reverse();
    const showEmpty = this._config.show_empty === true;
    this._setVisible(items.length > 0 || showEmpty);
    if (!items.length) {
      this.shadowRoot.innerHTML = `<style>${BASE_STYLE}</style>
        <ha-card><div class="header"><ha-icon icon="mdi:lightbulb-question-outline"></ha-icon>
        <span class="name">${esc(this._config.title || this.t("suggestions"))}</span></div>
        <div class="muted">${esc(this.t("no_suggestions"))}</div></ha-card>`;
      return;
    }
    const html = items
      .map((item) => {
        const buttons = (item.antworten || [])
          .map((answer) => {
            const active =
              this._input && this._input.id === item.id && this._input.answer === answer.antwort;
            return `<button data-id="${esc(item.id)}" data-answer="${esc(answer.antwort)}"
              data-input="${answer.eingabe ? "1" : ""}"
              class="${answer.antwort === "confirm" || active ? "primary" : ""}">
              ${esc(this._label(answer))}</button>`;
          })
          .join("");
        let input = "";
        if (this._input && this._input.id === item.id) {
          const isTime = this._input.answer === "time";
          input = `<div class="form">
            <label class="wide">${esc(isTime ? this.t("start") : this.t("sessions"))}
              <input data-field="input" type="${isTime ? "time" : "text"}"
                placeholder="${esc(this._input.placeholder || "")}"></label>
            <div class="buttons">
              <button class="primary" data-send>${esc(this.t("ok"))}</button>
              <button data-cancel>${esc(this.t("cancel"))}</button></div></div>`;
        }
        return `<div class="item">
          <div class="title">${esc(item.text)}</div>
          ${item.nachricht ? `<div class="muted">${esc(item.nachricht)}</div>` : ""}
          <div class="buttons">${buttons}</div>${input}</div>`;
      })
      .join("");
    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}
        .item { padding: 8px 0; border-bottom: 1px solid var(--divider-color); }
        .item:last-of-type { border-bottom: none; }
        .title { font-weight: 500; margin-bottom: 4px; }
      </style>
      <ha-card>
        <div class="header"><ha-icon icon="mdi:lightbulb-question-outline"></ha-icon>
          <span class="name">${esc(this._config.title || this.t("suggestions"))}</span>
          <span class="chip on">${items.length}</span></div>
        ${html}
        ${this._error ? `<div class="error">${esc(this._error)}</div>` : ""}
      </ha-card>`;

    this.shadowRoot.querySelectorAll("button[data-answer]").forEach((node) =>
      node.addEventListener("click", () => {
        const { id, answer } = node.dataset;
        if (node.dataset.input) {
          const item = items.find((i) => i.id === id);
          const spec = item?.antworten.find((a) => a.antwort === answer);
          this._input = { id, answer, placeholder: spec?.eingabe };
          this._error = null;
          this._render();
          this.shadowRoot.querySelector("[data-field=input]")?.focus();
          return;
        }
        this._respond({ vorschlag_id: id, antwort: answer });
      })
    );
    this.shadowRoot.querySelector("[data-send]")?.addEventListener("click", () => {
      const value = this.shadowRoot.querySelector("[data-field=input]")?.value?.trim();
      if (!value) return;
      this._respond({ vorschlag_id: this._input.id, antwort: this._input.answer, eingabe: value });
    });
    this.shadowRoot.querySelector("[data-cancel]")?.addEventListener("click", () => {
      this._input = null;
      this._render();
    });
  }

  async _respond(data) {
    try {
      await callService(this._hass, "respond_suggestion", data);
      this._input = null;
      this._error = null;
    } catch (err) {
      this._error = errorText(err);
    }
    this._render();
  }
}

// ---------------------------------------------------------------------------
// Excel import (tab of the correction card)
// ---------------------------------------------------------------------------
const IMPORT_ROLES = ["", "kind", "date", "time", "start", "end", "break", "location", "note"];
const IMPORT_MAX_SIZE = 10 * 1024 * 1024;
const IMPORT_STYLE = `
  .imp h3 { font-size: 1em; font-weight: 500; margin: 16px 0 4px; }
  .imp summary { cursor: pointer; font-weight: 500; padding: 8px 0; }
  .imp .assign { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px;
    padding: 6px 0; border-bottom: 1px solid var(--divider-color); }
  .imp .assign > .grow { flex: 1 1 160px; min-width: 0; overflow-wrap: anywhere; }
  .imp .assign > select, .imp .assign > input { flex: 0 1 200px; min-width: 0; }
  .imp .count { display: flex; justify-content: space-between; gap: 12px; padding: 2px 0; }
  .imp .count b { font-variant-numeric: tabular-nums; font-weight: 500; }
  .imp .day { padding: 6px 0; border-bottom: 1px solid var(--divider-color); }
  .imp .day .head { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px;
    justify-content: space-between; }
  .imp .times { font-size: 0.9em; font-variant-numeric: tabular-nums; }
  .imp button.link { border: none; background: none; padding: 2px 0; border-radius: 0;
    color: var(--primary-color); text-decoration: underline; }
  .imp .last { margin-top: 12px; }
  .imp .chips { display: flex; flex-wrap: wrap; gap: 4px 12px; }
  .imp .notice { padding: 8px; border-radius: 8px; margin: 8px 0;
    background: var(--secondary-background-color); }
`;

class ImportPanel {
  constructor(card) {
    this._card = card;
    this._data = null; // preview of the backend
    this._busy = null; // text shown while waiting
    this._error = null;
    this._message = null;
    this._history = null;
    this._confirm = null; // import to take back: {id, place: "message" | "history"}
    this._last = null; // the import just made
    this._folds = new Set();
    this._locations = {}; // label → location chosen in this dialog
    this._resetTable();
    // one element for the whole life of the card: a new rendering while the
    // file dialog is open must not lose it
    this._input = document.createElement("input");
    this._input.type = "file";
    this._input.accept =
      ".xlsx,.xlsm,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    this._input.addEventListener("change", () => {
      const file = this._input.files?.[0];
      if (file) this._open(file).then(() => (this._input.value = ""));
    });
  }

  _resetTable() {
    this._headerRow = null;
    this._columns = null; // index → role, once the user changed something
    this._replace = new Set();
  }

  t(key, values) {
    return this._card.t(key, values);
  }

  /** The tab was opened: times may have changed since the last visit. */
  activate() {
    this._loadHistory();
    if (this._data) this._preview();
  }

  _errorText(err) {
    const key = `imp_err_${err?.code}`;
    const text = this.t(key);
    return text === key ? errorText(err) : text;
  }

  async _call(command, data = {}) {
    return this._card.hass.callWS({ type: `${DOMAIN}/import_${command}`, ...data });
  }

  /** Run a step with a busy text; errors are shown in the card. */
  async _step(text, action) {
    if (this._busy) return;
    this._busy = text;
    this._error = null;
    this._card._schedule();
    try {
      await action();
    } catch (err) {
      this._error = this._errorText(err);
      if (err?.code === "upload_expired") this._data = null;
    } finally {
      this._busy = null;
      this._card._schedule();
    }
  }

  async _loadHistory() {
    try {
      this._history = (await this._call("list")).imports;
    } catch (_err) {
      this._history = [];
    }
    this._card._schedule();
  }

  _open(file) {
    this._message = null;
    this._last = null;
    return this._step(this.t("imp_reading"), async () => {
      if (file.size > IMPORT_MAX_SIZE) throw { code: "too_large" };
      const body = new FormData();
      // the file name is sent separately: the upload refuses unusual names
      body.append("file", file, "timesheet.xlsx");
      const response = await this._card.hass.fetchWithAuth("/api/file_upload", {
        method: "POST",
        body,
      });
      if (response.status === 413) throw { code: "too_large" };
      if (!response.ok) {
        throw { message: this.t("imp_err_upload", { status: response.status }) };
      }
      const { file_id } = await response.json();
      this._resetTable();
      this._locations = {};
      this._folds = new Set();
      this._data = await this._call("open", { file_id, name: file.name.slice(0, 255) });
      if (this._data.missing.length) this._folds.add("columns");
    });
  }

  _request() {
    const data = { upload_id: this._data.upload_id, sheet: this._data.sheet };
    if (this._headerRow !== null) data.header_row = this._headerRow;
    if (this._columns) data.columns = this._columns;
    if (Object.keys(this._locations).length) data.locations = this._locations;
    return data;
  }

  _preview() {
    return this._step(this.t("loading"), async () => {
      this._data = await this._call("preview", this._request());
      if (this._data.missing.length) this._folds.add("columns");
      const conflicts = new Set(this._days("conflict").map((day) => day.date));
      this._replace = new Set([...this._replace].filter((date) => conflicts.has(date)));
    });
  }

  _apply() {
    return this._step(this.t("loading"), async () => {
      const result = await this._call("apply", {
        ...this._request(),
        replace: [...this._replace],
      });
      this._last = result.import;
      this._message = this._last
        ? [
            this.t("imp_done", { days: this._last.days, sessions: this._last.sessions }),
            this._last.replaced ? this.t("imp_done_replaced", { n: this._last.replaced }) : "",
          ].join(" ")
        : null;
      this._replace = new Set();
      this._data = await this._call("preview", this._request());
      this._history = (await this._call("list")).imports;
      this._card._day = null; // load the shown day again
    });
  }

  _undo(id) {
    return this._step(this.t("loading"), async () => {
      const result = await this._call("undo", { import_id: id });
      this._confirm = null;
      this._last = null;
      this._message = [
        this.t("imp_undone", result),
        result.changed ? this.t("imp_undone_changed", { n: result.changed }) : "",
        result.blocked ? this.t("imp_undone_blocked", { n: result.blocked }) : "",
      ].join(" ");
      this._history = (await this._call("list")).imports;
      if (this._data) this._data = await this._call("preview", this._request());
      this._card._day = null;
    });
  }

  _days(status) {
    return this._data.days.filter((day) => day.status === status);
  }

  // --- rendering -----------------------------------------------------------
  render() {
    const busy = this._busy ? `<div class="muted">${esc(this._busy)}</div>` : "";
    return `<div class="imp">
      ${this._message ? this._renderMessage() : ""}
      ${this._data ? this._renderPreview() : this._renderStart()}
      ${this._renderHistory()}
      ${busy}
      ${this._error ? `<div class="error">${esc(this._error)}</div>` : ""}</div>`;
  }

  _renderMessage() {
    const undo = this._last
      ? this._renderConfirm(this._last, "message") ||
        `<div class="buttons"><button data-imp-undo="${esc(this._last.id)}" data-imp-place-of="message">
          <ha-icon icon="mdi:undo"></ha-icon>${esc(this.t("imp_undo"))}</button></div>`
      : "";
    return `<div class="notice" data-imp-message>${esc(this._message)}${undo}</div>`;
  }

  /** The question before an import is taken back, where the user asked for it. */
  _renderConfirm(item, place) {
    if (this._confirm?.id !== item.id || this._confirm.place !== place) return "";
    return `<div class="form" data-imp-confirm><div class="wide">${esc(
      this.t("imp_undo_confirm", { file: item.file })
    )}</div><div class="buttons">
      <button class="danger" data-imp-undo-now ${this._busy ? "disabled" : ""}>${esc(
        this.t("imp_undo")
      )}</button>
      <button data-imp-undo-cancel>${esc(this.t("cancel"))}</button></div></div>`;
  }

  _fileButton(label, primary) {
    return `<div class="buttons">
      <button class="${primary ? "primary" : ""}" data-imp-choose ${this._busy ? "disabled" : ""}>
        <ha-icon icon="mdi:microsoft-excel"></ha-icon>${esc(label)}</button>
      <span data-imp-file hidden></span></div>`;
  }

  _renderStart() {
    return `<div class="muted">${esc(this.t("imp_intro"))}</div>
      ${this._fileButton(this.t("imp_choose"), true)}`;
  }

  _fold(name, title, body) {
    return `<details data-imp-fold="${name}" ${this._folds.has(name) ? "open" : ""}>
      <summary>${esc(title)}</summary>${body}</details>`;
  }

  _options(options, selected) {
    return options
      .map(
        ([value, label]) =>
          `<option value="${esc(value)}" ${value === selected ? "selected" : ""}>${esc(
            label
          )}</option>`
      )
      .join("");
  }

  _renderPreview() {
    const data = this._data;
    const sheets =
      data.sheets.length > 1
        ? `<div class="assign"><span class="grow">${esc(this.t("imp_sheet"))}</span>
          <select data-imp-sheet>${this._options(
            data.sheets.map((name, index) => [index, name]),
            data.sheet
          )}</select></div>`
        : "";
    const count = this._days("new").length + this._replace.size;
    return `<div class="row"><ha-icon icon="mdi:microsoft-excel"></ha-icon>
        <span class="grow">${esc(data.name)}</span></div>
      ${sheets}
      ${this._renderColumns()}
      ${this._renderPlaces()}
      ${data.missing.length ? "" : this._renderResult()}
      <div class="buttons">
        <button class="primary" data-imp-apply ${count && !this._busy ? "" : "disabled"}>
          <ha-icon icon="mdi:import"></ha-icon>${esc(this.t("imp_apply", { n: count }))}</button>
      </div>
      ${this._fileButton(this.t("imp_other_file"), false)}`;
  }

  _renderColumns() {
    const data = this._data;
    const roles = IMPORT_ROLES.map((role) => [role, this.t(`imp_role_${role}`)]);
    const missing = data.missing.length
      ? `<div class="warning" data-imp-missing>${esc(
          this.t("imp_columns_missing", {
            roles: data.missing.map((role) => this.t(`imp_role_${role}`)).join(", "),
          })
        )}</div>`
      : "";
    const columns = data.columns
      .map((column) => {
        const letter = this.t("imp_column", { letter: column.letter });
        const example = column.example ? this.t("imp_example", { value: column.example }) : "";
        const details = [column.header ? letter : "", example].filter(Boolean).join(" · ");
        return `<div class="assign"><span class="grow">${esc(column.header || letter)}
          <span class="muted">${esc(details)}</span></span>
          <select data-imp-column="${column.index}">${this._options(
            roles,
            column.role || ""
          )}</select></div>`;
      })
      .join("");
    const used = data.columns
      .filter((column) => column.role)
      .map((column) => column.header || column.letter);
    const title = `${this.t("imp_columns")}${used.length ? `: ${used.join(", ")}` : ""}`;
    return this._fold(
      "columns",
      title,
      `${missing}${columns}
      <div class="assign"><span class="grow">${esc(this.t("imp_header_row"))}</span>
        <input type="number" min="0" data-imp-header value="${data.header_row ?? 0}"></div>`
    );
  }

  _renderPlaces() {
    const labels = this._data.labels;
    if (!labels.length) return "";
    const rows = labels
      .map(({ label, count, location }) => {
        const options = [
          ...(location ? [] : [["", this.t("imp_place_choose")]]),
          ...LOCATIONS.map((loc) => [loc, this.t(loc)]),
          ["skip", this.t("imp_place_skip")],
        ];
        return `<div class="assign"><span class="grow">${esc(label || this.t("imp_place_none"))}
          <span class="muted">(${count})</span></span>
          <select data-imp-place="${esc(label)}">${this._options(options, location || "")}</select>
        </div>`;
      })
      .join("");
    return `<h3>${esc(this.t("imp_places"))}</h3>${rows}`;
  }

  _times(sessions) {
    return sessions
      .map((item) => {
        const pause = item.break ? ` (${this.t("break")} ${item.break} min)` : "";
        return esc(`${item.start}–${item.end} ${this.t(item.location)}${pause}`);
      })
      .join("<br>");
  }

  _dayLink(date) {
    return `<button class="link" data-imp-day="${esc(date)}">${esc(
      fmtDate(this._card.hass, date)
    )}</button>`;
  }

  _renderResult() {
    const data = this._data;
    const counts = [
      ["new", this._days("new").length],
      ["existing", this._days("existing").length],
      ["conflict", this._days("conflict").length],
      ["running", this._days("running").length],
      ["issues", data.issues.length],
      ["unassigned", data.unassigned],
      ["skipped", data.skipped],
      ["future", data.future],
      ["without_times", data.without_times],
      ["repeated", data.repeated],
    ]
      .filter(([, count]) => count)
      .map(
        ([key, count]) =>
          `<div class="count" data-imp-count="${key}"><span>${esc(this.t(`imp_n_${key}`))}</span>
            <b>${count}</b></div>`
      )
      .join("");
    const nothing = counts ? "" : `<div class="warning">${esc(this.t("imp_nothing"))}</div>`;
    const changes = this._days("new").length + this._days("conflict").length;
    return `<h3>${esc(this.t("imp_preview"))}</h3>${counts}${nothing}
      ${this._renderConflicts()}${this._renderIssues()}${this._renderTrips()}
      ${data.days.length ? this._renderDays() : ""}
      ${changes ? `<div class="muted last">${esc(this.t("imp_retroactive"))}</div>` : ""}`;
  }

  _renderConflicts() {
    const days = this._days("conflict");
    if (!days.length) return "";
    const all =
      days.length > 1
        ? `<label class="check"><input type="checkbox" data-imp-replace-all ${
            this._replace.size === days.length ? "checked" : ""
          }>${esc(this.t("imp_replace_all"))}</label>`
        : "";
    const rows = days
      .map(
        (day) => `<div class="day"><div class="head"><span>${esc(
          fmtDate(this._card.hass, day.date)
        )}</span>
          <label class="check"><input type="checkbox" data-imp-replace="${day.date}" ${
            this._replace.has(day.date) ? "checked" : ""
          }>${esc(this.t("imp_replace"))}</label></div>
          <div class="times"><span class="muted">${esc(this.t("imp_existing_times"))}:</span>
            ${this._times(day.existing)}</div>
          <div class="times"><span class="muted">${esc(this.t("imp_file_times"))}:</span>
            ${this._times(day.sessions)}</div></div>`
      )
      .join("");
    return `<h3>${esc(this.t("imp_n_conflict"))}</h3>
      <div class="muted">${esc(this.t("imp_conflicts_hint"))}</div>${all}${rows}`;
  }

  _renderIssues() {
    const issues = this._data.issues;
    if (!issues.length) return "";
    const rows = issues
      .map(
        (issue) => `<div class="day"><span class="muted">${esc(
          this.t("imp_row", { row: issue.row })
        )}</span> ${issue.date ? this._dayLink(issue.date) : ""}
          <span class="times">${esc(
            this.t(`imp_issue_${issue.code}`, { text: issue.text ?? "" }).trim()
          )}</span></div>`
      )
      .join("");
    return `<h3>${esc(this.t("imp_n_issues"))}</h3>
      <div class="muted">${esc(this.t("imp_issues_hint"))}</div>${rows}`;
  }

  _renderTrips() {
    const days = this._data.days.filter(
      (day) =>
        day.trip_missing &&
        (["new", "existing"].includes(day.status) || this._replace.has(day.date))
    );
    if (!days.length) return "";
    return `<h3>${esc(this.t("imp_trips"))}</h3>
      <div class="muted">${esc(this.t("imp_trips_hint"))}</div>
      <div class="chips" data-imp-trips>${days.map((day) => this._dayLink(day.date)).join("")}</div>`;
  }

  _renderDays() {
    const rows = this._data.days
      .map(
        (day) => `<div class="day"><div class="head"><span>${esc(
          fmtDate(this._card.hass, day.date)
        )}</span><span class="chip ${day.status === "new" ? "on" : ""}">${esc(
          this.t(`imp_status_${day.status}`)
        )}</span></div><div class="times">${this._times(day.sessions)}</div></div>`
      )
      .join("");
    return this._fold("days", `${this.t("imp_all_days")} (${this._data.days.length})`, rows);
  }

  _renderHistory() {
    if (!this._history?.length) return "";
    const rows = this._history
      .map((item) => {
        const values = { days: item.days, sessions: item.sessions };
        const range = [...new Set([item.first, item.last])]
          .map((date) => fmtDate(this._card.hass, date))
          .join(" – ");
        const action = item.undone
          ? `<span class="chip">${esc(this.t("imp_history_undone"))}</span>`
          : `<button data-imp-undo="${esc(item.id)}">${esc(this.t("imp_undo"))}</button>`;
        return `<div class="day"><div class="head"><span>${esc(item.file)}
          <span class="muted"><br>${esc(range)} · ${esc(this.t("imp_history_item", values))}</span>
          </span>${action}</div>${this._renderConfirm(item, "history")}</div>`;
      })
      .join("");
    return `<h3>${esc(this.t("imp_history"))}</h3>${rows}`;
  }

  // --- events --------------------------------------------------------------
  bind(root) {
    const on = (selector, event, handler) =>
      root
        .querySelectorAll(selector)
        .forEach((node) => node.addEventListener(event, () => handler(node)));
    root.querySelector("[data-imp-file]")?.append(this._input);
    on("[data-imp-choose]", "click", () => this._input.click());
    on("[data-imp-fold]", "toggle", (node) => {
      if (node.open) this._folds.add(node.dataset.impFold);
      else this._folds.delete(node.dataset.impFold);
    });
    on("[data-imp-sheet]", "change", (node) => {
      this._resetTable();
      this._data.sheet = Number(node.value);
      this._preview();
    });
    on("[data-imp-header]", "change", (node) => {
      const row = Number(node.value);
      if (!Number.isInteger(row) || row < 0) return;
      this._headerRow = row;
      this._columns = null; // other headers: recognise the columns again
      this._preview();
    });
    on("[data-imp-column]", "change", (node) => this._setColumn(node));
    on("[data-imp-place]", "change", (node) => {
      this._locations[node.dataset.impPlace] = node.value || null;
      this._preview();
    });
    on("[data-imp-replace]", "change", (node) => {
      if (node.checked) this._replace.add(node.dataset.impReplace);
      else this._replace.delete(node.dataset.impReplace);
      this._card._schedule();
    });
    on("[data-imp-replace-all]", "change", (node) => {
      const days = node.checked ? this._days("conflict").map((day) => day.date) : [];
      this._replace = new Set(days);
      this._card._schedule();
    });
    on("[data-imp-day]", "click", (node) => this._card._showDay(node.dataset.impDay));
    on("[data-imp-apply]", "click", () => this._apply());
    on("[data-imp-undo]", "click", (node) => {
      this._confirm = {
        id: node.dataset.impUndo,
        place: node.dataset.impPlaceOf || "history",
      };
      this._card._schedule();
    });
    on("[data-imp-undo-cancel]", "click", () => {
      this._confirm = null;
      this._card._schedule();
    });
    on("[data-imp-undo-now]", "click", () => this._undo(this._confirm.id));
  }

  /** Assign a column; a meaning belongs to one column only. */
  _setColumn(node) {
    const index = Number(node.dataset.impColumn);
    const role = node.value || null;
    const columns = {};
    this._data.columns.forEach((column) => {
      columns[column.index] = role && column.role === role ? null : column.role;
    });
    columns[index] = role;
    this._columns = columns;
    this._folds.add("columns");
    this._preview();
  }
}

// ---------------------------------------------------------------------------
// Correction card: sessions and breaks of a day, day type, export, import
// ---------------------------------------------------------------------------
class ArbeitszeitCorrectionCard extends ArbeitszeitBaseCard {
  static getStubConfig() {
    return {};
  }

  constructor() {
    super();
    this._tab = "sessions";
    this._date = null;
    this._day = null;
    this._form = null; // {kind: edit|add|add_break|remove|discard|remove_break, id}
    this._message = null;
    this._error = null;
    this._busy = false;
    this._import = new ImportPanel(this);
  }

  _configChanged() {
    if (this._config.tab) this._tab = this._config.tab;
  }

  /** Open a day in the sessions tab (from the import preview). */
  _showDay(date) {
    this._tab = "sessions";
    this._setDate(date);
  }

  _keys() {
    return ["work_today"];
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  getCardSize() {
    return 6;
  }

  _needsRender(old, hass) {
    const changed = super._needsRender(old, hass);
    if (!old) return true;
    // follow the running day while nothing is being edited
    if (changed && !this._form && this._date === todayIso(hass)) this._load();
    return old.locale !== hass.locale;
  }

  _mapChanged() {
    if (!this._day) this._load();
    else this._schedule();
  }

  async _load() {
    if (!this._hass) return;
    if (!this._date) this._date = todayIso(this._hass);
    const date = this._date;
    try {
      const day = await this._hass.callWS({ type: `${DOMAIN}/day`, datum: date });
      if (date !== this._date) return;
      this._day = day;
      this._error = null;
    } catch (err) {
      this._day = null;
      this._error = errorText(err);
    }
    this._schedule();
  }

  _render() {
    if (!this._day && !this._error) {
      if (!this._loading) {
        this._loading = true;
        this._load().finally(() => {
          this._loading = false;
        });
      }
    }
    const tabs = ["sessions", "day_type", "export", "import"]
      .map(
        (tab) => `<button data-tab="${tab}" class="${tab === this._tab ? "primary" : ""}">
          ${esc(this.t(`tab_${tab}`))}</button>`
      )
      .join("");
    let body = "";
    if (this._tab === "export") body = this._renderExport();
    else if (this._tab === "import") {
      if (!this._import.opened) {
        this._import.opened = true;
        this._import.activate();
      }
      body = this._import.render();
    } else if (!this._day) body = `<div class="muted">${esc(this.t("loading"))}</div>`;
    else if (this._tab === "day_type") body = this._renderDayType();
    else body = this._renderSessions();

    const dateBar =
      ["export", "import"].includes(this._tab)
        ? ""
        : `<div class="datebar">
          <button class="icon" data-shift="-1" title="−1"><ha-icon icon="mdi:chevron-left"></ha-icon></button>
          <input type="date" data-date value="${esc(this._date || "")}">
          <button class="icon" data-shift="1" title="+1"><ha-icon icon="mdi:chevron-right"></ha-icon></button>
          <span class="muted">${this._date ? esc(fmtDate(this._hass, this._date)) : ""}</span>
        </div>`;

    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}
        .tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
        .datebar { display: flex; align-items: center; gap: 4px; margin-bottom: 8px; }
        .sums { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 8px 0; }
        .ok { color: var(--success-color, #43a047); margin-top: 8px; }
        ul.files { margin: 4px 0 0; padding-left: 18px; }
        .row.trip { align-items: flex-start; }
        .mealrow { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px;
          padding: 4px 0; font-size: 0.9em; }
        .mealrow > span { min-width: 120px; }
        .mealrow > input { flex: 1 1 160px; min-width: 0; }
        .placeshead { display: flex; flex-wrap: wrap; align-items: center;
          justify-content: space-between; gap: 4px 12px; }
        .form .label { font-size: 0.85em; color: var(--secondary-text-color); }
        label.check { flex-direction: row; align-items: center; gap: 4px; font-size: 0.9em;
          color: var(--primary-text-color); }
        ${IMPORT_STYLE}
      </style>
      <ha-card>
        <div class="header"><ha-icon icon="mdi:calendar-edit"></ha-icon>
          <span class="name">${esc(this._config.title || this.t("correction"))}</span></div>
        <div class="tabs">${tabs}</div>
        ${dateBar}
        ${body}
        ${this._message ? `<div class="ok">${this._message}</div>` : ""}
        ${this._error ? `<div class="error">${esc(this._error)}</div>` : ""}
      </ha-card>`;
    this._bind();
  }

  _locationOptions(selected) {
    return LOCATIONS.map(
      (loc) => `<option value="${loc}" ${loc === selected ? "selected" : ""}>${esc(
        this.t(loc)
      )}</option>`
    ).join("");
  }

  _formButtons(saveLabel, danger = false) {
    return `<div class="buttons">
      <button class="${danger ? "danger" : "primary"}" data-submit ${this._busy ? "disabled" : ""}>
        ${esc(saveLabel)}</button>
      <button data-close>${esc(this.t("cancel"))}</button></div>`;
  }

  _renderForm(session) {
    const form = this._form;
    if (form.kind === "edit") {
      const open = session.open;
      return `<div class="form" data-form>
        <label>${esc(this.t("start"))}<input type="time" name="start"
          value="${esc(localClock(session.start))}"></label>
        ${
          open
            ? ""
            : `<label>${esc(this.t("end"))}<input type="time" name="ende"
          value="${esc(localClock(session.end))}"></label>
        <label>${esc(this.t("location"))}<select name="ort">${this._locationOptions(
          session.location
        )}</select></label>`
        }
        <label class="wide">${esc(this.t("reason"))}<input type="text" name="begruendung"></label>
        ${this._formButtons(this.t("save"))}</div>`;
    }
    const range = `${localClock(session.start)}–${session.open ? "…" : localClock(session.end)}`;
    const text =
      form.kind === "discard"
        ? this.t("confirm_discard", { start: localClock(session.start) })
        : form.kind === "remove_break"
          ? this.t("confirm_remove_break", { range: session.label })
          : this.t("confirm_remove", { range });
    return `<div class="form" data-form>
      <div class="wide">${esc(text)}</div>
      <label class="wide">${esc(this.t("reason"))}<input type="text" name="begruendung"></label>
      ${this._formButtons(form.kind === "discard" ? this.t("discard") : this.t("remove"), true)}
    </div>`;
  }

  _tripRange(trip) {
    return trip.open
      ? this.t("trip_running", { start: localDayClock(trip.start) })
      : `${localDayClock(trip.start)} – ${localDayClock(trip.end)}`;
  }

  _renderTrip() {
    const trip = this._day.trip;
    if (!trip) return "";
    const kind = trip.open ? "" : ` · ${this.t(trip.multi_day ? "multi_day" : "one_day")}`;
    const limit = trip.unlimited ? ` · ${esc(this.t("unlimited_short"))}` : "";
    const note = trip.note ? ` · ${esc(trip.note)}` : "";
    const day = trip.days.find((d) => d.date === this._day.date);
    const street = day?.street ? ` (${day.street})` : "";
    const place = day?.place ? `${day.place}${street}` : "";
    let details = "";
    if (trip.open) {
      if (place) {
        details = `<div class="muted">${esc(this.t("trip_this_day", { text: place }))}</div>`;
      }
    } else {
      let text = this.t(day?.expired ? "trip_expired" : "trip_no_allowance");
      if (day && day.allowance > 0) {
        const meals = day.meals
          ? ` (${[...day.meals].map((m) => this.t(`meal_${m}`)).join(", ")})`
          : "";
        text =
          day.cut > 0
            ? `${fmtEuro(this._hass, day.allowance)} − ${fmtEuro(this._hass, day.cut)}${meals} = ${fmtEuro(this._hass, day.net)}`
            : fmtEuro(this._hass, day.allowance);
      }
      if (place) text = `${place} · ${text}`;
      details = `<div class="muted">${esc(this.t("trip_this_day", { text }))}</div>
        <div class="muted">${esc(
          this.t("trip_total", {
            net: fmtEuro(this._hass, trip.net),
            reimbursed: fmtEuro(this._hass, trip.reimbursed_total),
            deductible: fmtEuro(this._hass, trip.deductible),
          })
        )}</div>`;
    }
    const form = this._form && this._form.id === trip.id ? this._renderTripForm(trip) : "";
    return `<div class="row trip" data-trip-row>
        <ha-icon icon="mdi:bag-suitcase-outline"></ha-icon>
        <div class="grow"><span class="value">${esc(this._tripRange(trip))}</span> ${esc(
          this.t("trip")
        )}<span class="muted">${esc(kind)}${limit}${note}</span>${details}</div>
        <button class="icon" title="${esc(this.t("edit"))}" data-trip-edit="${esc(trip.id)}">
          <ha-icon icon="mdi:pencil"></ha-icon></button>
        <button class="icon" title="${esc(trip.open ? this.t("discard") : this.t("remove"))}"
          data-trip-remove="${esc(trip.id)}"><ha-icon icon="mdi:delete-outline"></ha-icon></button>
      </div>${form}`;
  }

  _renderTripForm(trip) {
    const form = this._form;
    if (form.kind === "trip_remove") {
      const text = trip.open
        ? this.t("confirm_discard_trip", { start: localDayClock(trip.start) })
        : this.t("confirm_remove_trip", { range: this._tripRange(trip) });
      return `<div class="form" data-form>
        <div class="wide">${esc(text)}</div>
        ${this._formButtons(trip.open ? this.t("discard") : this.t("remove"), true)}</div>`;
    }
    const isNew = !trip.id;
    const open = trip.open;
    const overnight = trip.overnight === true ? "ja" : trip.overnight === false ? "nein" : "";
    const option = (value, label) =>
      `<option value="${value}" ${value === overnight ? "selected" : ""}>${esc(label)}</option>`;
    let meals = "";
    if (!isNew && !open) {
      const rows = trip.days
        .map((day) => {
          const boxes = MEALS.map(
            (meal) => `<label class="check"><input type="checkbox" data-meal="${day.date}:${meal}"
              ${day.meals.includes(meal) ? "checked" : ""}>${esc(this.t(`meal_${meal}`))}</label>`
          ).join("");
          return `<div class="mealrow"><span>${esc(fmtDate(this._hass, day.date))}</span>${boxes}</div>`;
        })
        .join("");
      meals = `<div class="wide"><div class="label">${esc(this.t("meals"))}</div>${rows}</div>`;
    }
    const places = isNew
      ? `<label class="wide">${esc(this.t("trip_place_all"))}<input type="text" name="ort"
          list="places" maxlength="100"></label>`
      : this._renderPlaces(trip.days);
    const reimbursed =
      trip.reimbursed === null || trip.reimbursed === undefined ? "" : String(trip.reimbursed);
    return `<div class="form" data-form>
      <div class="wide muted">${esc(this.t("trip_hint"))}</div>
      <label class="datetime">${esc(this.t("trip_departure"))}<input type="datetime-local" name="abfahrt"
        value="${esc(localInput(trip.start))}"></label>
      <label class="datetime">${esc(open ? this.t("trip_return_open") : this.t("trip_return"))}<input
        type="datetime-local" name="rueckkehr" value="${esc(localInput(trip.end))}"></label>
      ${
        open
          ? ""
          : `<label>${esc(this.t("overnight"))}<select name="uebernachtung">
        ${option("", this.t("overnight_auto"))}${option("ja", this.t("yes"))}${option(
          "nein",
          this.t("overnight_no")
        )}</select></label>
      <label>${esc(this.t("reimbursed"))}<input type="number" min="0" step="0.01"
        name="erstattet" value="${esc(reimbursed)}" placeholder="${esc(
          this.t("reimbursed_auto")
        )}"></label>`
      }
      ${meals}
      ${places}
      <datalist id="places">${(this._day.places || [])
        .map((place) => `<option value="${esc(place)}"></option>`)
        .join("")}</datalist>
      ${
        isNew || open
          ? ""
          : `<label class="check wide"><input type="checkbox" data-unlimited
        ${trip.unlimited ? "checked" : ""}>${esc(this.t("unlimited"))}</label>`
      }
      <label class="wide">${esc(this.t("note"))}<input type="text" name="notiz"
        value="${esc(trip.note || "")}"></label>
      ${this._formButtons(this.t("save"))}</div>`;
  }

  /** Place of work per day of a trip (for the three-month limit). */
  _renderPlaces(days) {
    const rows = days
      .map((day) => {
        const date = fmtDate(this._hass, day.date);
        return `<div class="mealrow"><span>${esc(date)}</span><input type="text"
          data-place="${day.date}" list="places" maxlength="100" value="${esc(day.place || "")}"
          title="${esc(day.street || "")}" aria-label="${esc(
            `${this.t("trip_places")} ${date}`
          )}"></div>`;
      })
      .join("");
    const all =
      days.length > 1
        ? `<button data-place-all>${esc(this.t("place_for_all"))}</button>`
        : "";
    return `<div class="wide"><div class="placeshead"><span class="label">${esc(
      this.t("trip_places")
    )}</span>${all}</div>${rows}<div class="muted">${esc(this.t("place_hint"))}</div></div>`;
  }

  /** Copy the first entered place to all days of the form. */
  _placeForAll() {
    const inputs = [...this.shadowRoot.querySelectorAll("[data-place]")];
    const first = inputs.find((node) => node.value.trim());
    if (first) inputs.forEach((node) => (node.value = first.value.trim()));
  }

  _renderSessions() {
    const day = this._day;
    const rows = [];
    for (const session of day.sessions) {
      const range = `${localClock(session.start)}–${
        session.open ? `… (${this.t("running_short")})` : localClock(session.end)
      }`;
      const note = session.note ? ` · ${esc(session.note)}` : "";
      rows.push(`<div class="row">
        <ha-icon icon="${LOCATION_ICONS[session.location] || "mdi:briefcase"}"></ha-icon>
        <div class="grow"><span class="value">${esc(range)}</span> ${esc(
          this.t(session.location)
        )}<span class="muted">${note}</span></div>
        <button class="icon" title="${esc(this.t("edit"))}" data-edit="${esc(session.id)}">
          <ha-icon icon="mdi:pencil"></ha-icon></button>
        <button class="icon" title="${esc(session.open ? this.t("discard") : this.t("remove"))}"
          data-remove="${esc(session.id)}"><ha-icon icon="mdi:delete-outline"></ha-icon></button>
      </div>`);
      if (this._form && this._form.id === session.id) rows.push(this._renderForm(session));
    }
    for (const item of day.breaks) {
      const label = item.start
        ? `${localClock(item.start)}–${localClock(item.end)}`
        : `${item.minutes} min`;
      const note = item.note ? ` · ${esc(item.note)}` : "";
      rows.push(`<div class="row">
        <ha-icon icon="mdi:coffee-outline"></ha-icon>
        <div class="grow"><span class="value">${esc(label)}</span> ${esc(this.t("break"))}
          <span class="muted">${note}</span></div>
        <button class="icon" title="${esc(this.t("remove"))}" data-remove-break="${esc(item.id)}">
          <ha-icon icon="mdi:delete-outline"></ha-icon></button>
      </div>`);
      if (this._form && this._form.id === item.id) {
        rows.push(this._renderForm({ ...item, label }));
      }
    }
    if (!rows.length) rows.push(`<div class="muted">${esc(this.t("no_entries"))}</div>`);
    const trip = this._renderTrip();

    let addForm = "";
    if (this._form?.kind === "add") {
      addForm = `<div class="form" data-form>
        <label>${esc(this.t("start"))}<input type="time" name="start"></label>
        <label>${esc(this.t("end"))}<input type="time" name="ende"></label>
        <label>${esc(this.t("location"))}<select name="ort">${this._locationOptions(
          day.day_type in LOCATION_ICONS ? day.day_type : "homeoffice"
        )}</select></label>
        <label class="wide">${esc(this.t("reason"))}<input type="text" name="begruendung"></label>
        ${this._formButtons(this.t("save"))}</div>`;
    } else if (this._form?.kind === "trip_add") {
      addForm = this._renderTripForm({
        id: null,
        open: false,
        start: `${day.date}T07:00`,
        end: `${day.date}T18:00`,
        overnight: null,
        reimbursed: null,
        note: "",
      });
    } else if (this._form?.kind === "add_break") {
      addForm = `<div class="form" data-form>
        <label>${esc(this.t("start"))}<input type="time" name="start"></label>
        <label>${esc(this.t("end"))}<input type="time" name="ende"></label>
        <label>${esc(this.t("duration"))}<input type="number" min="1" max="600" name="dauer"></label>
        <label class="wide">${esc(this.t("reason"))}<input type="text" name="begruendung"></label>
        ${this._formButtons(this.t("save"))}</div>`;
    }

    const sums = `<div class="sums muted">
      <span>${esc(this.t("net"))} <b>${esc(fmtMinutes(day.net_minutes))}</b></span>
      <span>${esc(this.t("gross"))} ${esc(fmtMinutes(day.gross_minutes))}</span>
      <span>${esc(this.t("breaks"))} ${esc(fmtMinutes(day.break_minutes))}</span>
      <span>${esc(this.t("target"))} ${esc(fmtMinutes(day.target_minutes))}</span>
      <span>${esc(this._dayTypeText(day))}</span>
    </div>`;

    const addTrip = day.trip
      ? ""
      : `<button data-add-trip><ha-icon icon="mdi:bag-suitcase-outline"></ha-icon>${esc(
          this.t("add_trip")
        )}</button>`;
    return `${trip}${rows.join("")}${sums}
      <div class="buttons">
        <button data-add><ha-icon icon="mdi:plus"></ha-icon>${esc(this.t("add_session"))}</button>
        <button data-add-break><ha-icon icon="mdi:coffee-outline"></ha-icon>${esc(
          this.t("add_break")
        )}</button>
        ${addTrip}
      </div>${addForm}`;
  }

  // "Feiertag: Ostermontag"; other types keep their name in front of the holiday
  _dayTypeText(day) {
    const type = this.t(day.day_type);
    if (!day.holiday) return type;
    return day.day_type === "holiday"
      ? `${type}: ${day.holiday}`
      : `${type} · ${this.t("holiday")}: ${day.holiday}`;
  }

  _renderDayType() {
    const day = this._day;
    const manual = day.manual_day_type || "automatic";
    const options = ["automatic", ...DAY_TYPES]
      .map(
        (type) => `<option value="${type}" ${type === manual ? "selected" : ""}>${esc(
          this.t(type === "free" ? "free_flex" : type)
        )}</option>`
      )
      .join("");
    const car = day.company_car_used === true ? "ja" : day.company_car_used === false ? "nein" : "";
    return `<div class="muted">${esc(this.t("current"))}: ${esc(this._dayTypeText(day))}</div>
      <div class="form" data-form>
        <label>${esc(this.t("day_type"))}<select name="typ">${options}</select></label>
        <label>${esc(this.t("company_car"))}<select name="dienstwagen_genutzt">
          <option value="automatisch">${esc(this.t("automatic"))}</option>
          <option value="ja" ${car === "ja" ? "selected" : ""}>${esc(this.t("yes"))}</option>
          <option value="nein" ${car === "nein" ? "selected" : ""}>${esc(this.t("no"))}</option>
        </select></label>
        <label class="wide">${esc(this.t("reason"))}<input type="text" name="begruendung"></label>
        <div class="buttons"><button class="primary" data-save-day-type ${
          this._busy ? "disabled" : ""
        }>${esc(this.t("save"))}</button></div>
      </div>`;
  }

  _renderExport() {
    const today = todayIso(this._hass);
    const first = this._exportFrom || `${today.slice(0, 4)}-01-01`;
    const last = this._exportTo || today;
    return `<div class="form" data-form>
      <label>${esc(this.t("from"))}<input type="date" name="von" value="${esc(first)}"></label>
      <label>${esc(this.t("to"))}<input type="date" name="bis" value="${esc(last)}"></label>
      <div class="buttons"><button class="primary" data-export ${this._busy ? "disabled" : ""}>
        <ha-icon icon="mdi:file-export-outline"></ha-icon>${esc(this.t("export"))}</button></div>
    </div>`;
  }

  _values() {
    const values = {};
    this.shadowRoot.querySelectorAll("[data-form] [name]").forEach((node) => {
      const value = node.value?.trim();
      if (value) values[node.name] = value;
    });
    return values;
  }

  _bind() {
    const root = this.shadowRoot;
    const on = (selector, handler) =>
      root.querySelectorAll(selector).forEach((node) =>
        node.addEventListener("click", (ev) => handler(node, ev))
      );
    on("[data-tab]", (node) => {
      this._tab = node.dataset.tab;
      this._import.opened = false; // refresh the preview when the tab opens
      this._form = null;
      this._message = null;
      this._error = null;
      this._render();
    });
    on("[data-shift]", (node) => this._setDate(shiftDate(this._date, Number(node.dataset.shift))));
    root.querySelector("[data-date]")?.addEventListener("change", (ev) => {
      if (ev.target.value) this._setDate(ev.target.value);
    });
    on("[data-edit]", (node) => this._openForm({ kind: "edit", id: node.dataset.edit }));
    on("[data-remove]", (node) => {
      const session = this._day.sessions.find((s) => s.id === node.dataset.remove);
      this._openForm({ kind: session?.open ? "discard" : "remove", id: node.dataset.remove });
    });
    on("[data-remove-break]", (node) =>
      this._openForm({ kind: "remove_break", id: node.dataset.removeBreak })
    );
    on("[data-add]", () => this._openForm({ kind: "add" }));
    on("[data-add-break]", () => this._openForm({ kind: "add_break" }));
    on("[data-add-trip]", () => this._openForm({ kind: "trip_add" }));
    on("[data-trip-edit]", (node) =>
      this._openForm({ kind: "trip_edit", id: node.dataset.tripEdit })
    );
    on("[data-trip-remove]", (node) =>
      this._openForm({ kind: "trip_remove", id: node.dataset.tripRemove })
    );
    on("[data-place-all]", () => this._placeForAll());
    on("[data-close]", () => this._openForm(null));
    on("[data-submit]", () => this._submit());
    on("[data-save-day-type]", () => this._saveDayType());
    on("[data-export]", () => this._export());
    if (this._tab === "import") this._import.bind(root);
  }

  _setDate(date) {
    this._date = date;
    this._day = null;
    this._form = null;
    this._message = null;
    this._error = null;
    this._load();
    this._render();
  }

  _openForm(form) {
    this._form = form;
    this._message = null;
    this._error = null;
    this._render();
    this.shadowRoot.querySelector("[data-form] input, [data-form] select")?.focus();
  }

  async _run(service, data, returnResponse = false) {
    this._busy = true;
    this._error = null;
    this._message = null;
    try {
      return await callService(this._hass, service, data, returnResponse);
    } catch (err) {
      this._error = errorText(err);
      return undefined;
    } finally {
      this._busy = false;
    }
  }

  async _submit() {
    const form = this._form;
    const values = this._values();
    const reason = values.begruendung ? { begruendung: values.begruendung } : {};
    const date = this._day?.date || this._date;
    let ok;
    switch (form.kind) {
      case "edit": {
        const session = this._day.sessions.find((s) => s.id === form.id);
        const data = { sitzung_id: form.id, datum: date, ...reason };
        if (values.start && values.start !== localClock(session.start)) data.start = values.start;
        if (!session.open) {
          if (values.ende && values.ende !== localClock(session.end)) data.ende = values.ende;
          if (values.ort && values.ort !== session.location) data.ort = values.ort;
        }
        ok = await this._run("correct_session", data, true);
        break;
      }
      case "remove":
      case "discard":
        ok = await this._run(
          "correct_session",
          { sitzung_id: form.id, loeschen: true, ...reason },
          true
        );
        break;
      case "remove_break":
        ok = await this._run("add_pause", { pause_id: form.id, loeschen: true, ...reason }, true);
        break;
      case "add":
        ok = await this._run(
          "correct_session",
          { datum: date, start: values.start, ende: values.ende, ort: values.ort, ...reason },
          true
        );
        break;
      case "trip_add":
      case "trip_edit":
        ok = await this._submitTrip(form);
        if (ok === null) return;
        break;
      case "trip_remove":
        ok = await this._run("correct_trip", { reise_id: form.id, loeschen: true }, true);
        break;
      case "add_break": {
        const data = { datum: date, ...reason };
        if (values.dauer) data.dauer = Number(values.dauer);
        if (values.start) data.start = values.start;
        if (values.ende) data.ende = values.ende;
        ok = await this._run("add_pause", data, true);
        break;
      }
      default:
        return;
    }
    if (ok !== undefined && !this._error) {
      this._form = null;
      this._message = esc(this.t("saved"));
      await this._load();
    }
    this._render();
  }

  /** Only the changed fields of the trip; ``null`` if nothing changed. */
  async _submitTrip(form) {
    const values = {};
    this.shadowRoot.querySelectorAll("[data-form] [name]").forEach((node) => {
      values[node.name] = node.value?.trim() ?? "";
    });
    const trip = form.kind === "trip_edit" ? this._day.trip : null;
    const data = trip ? { reise_id: trip.id } : {};
    const changed = (name, old) => values[name] !== undefined && values[name] !== (old ?? "");
    if (!trip || changed("abfahrt", localInput(trip.start))) data.abfahrt = values.abfahrt;
    if (values.rueckkehr && (!trip || changed("rueckkehr", localInput(trip.end)))) {
      data.rueckkehr = values.rueckkehr;
    }
    if (values.uebernachtung !== undefined) {
      const old = trip?.overnight === true ? "ja" : trip?.overnight === false ? "nein" : "";
      if (values.uebernachtung !== old) data.uebernachtung = values.uebernachtung || "automatisch";
    }
    if (values.erstattet !== undefined) {
      const old = trip?.reimbursed ?? null;
      if (values.erstattet === "" && old !== null) data.erstattet = "automatisch";
      else if (values.erstattet !== "" && Number(values.erstattet) !== old) {
        data.erstattet = Number(values.erstattet);
      }
    }
    if (values.ort) data.orte = values.ort;
    const places = {};
    this.shadowRoot.querySelectorAll("[data-place]").forEach((node) => {
      const old = trip?.days.find((day) => day.date === node.dataset.place)?.place ?? "";
      if (node.value.trim() !== old) places[node.dataset.place] = node.value.trim();
    });
    if (Object.keys(places).length) data.orte = places;
    const unlimited = this.shadowRoot.querySelector("[data-unlimited]");
    if (unlimited && unlimited.checked !== Boolean(trip?.unlimited)) {
      data.ohne_dreimonatsfrist = unlimited.checked;
    }
    if (changed("notiz", trip?.note)) data.notiz = values.notiz;
    if (trip && !trip.open) {
      const meals = {};
      trip.days.forEach((day) => (meals[day.date] = ""));
      this.shadowRoot.querySelectorAll("[data-meal]").forEach((node) => {
        const [day, meal] = node.dataset.meal.split(":");
        if (node.checked) meals[day] += meal;
      });
      if (trip.days.some((day) => meals[day.date] !== day.meals)) data.mahlzeiten = meals;
    }
    if (trip && Object.keys(data).length === 1) {
      this._form = null;
      this._message = esc(this.t("no_change"));
      this._render();
      return null;
    }
    return this._run("correct_trip", data, true);
  }

  async _saveDayType() {
    const values = this._values();
    const data = {
      datum: this._date,
      typ: values.typ === "automatic" ? "automatisch" : values.typ,
      dienstwagen_genutzt: values.dienstwagen_genutzt || "automatisch",
    };
    if (values.begruendung) data.begruendung = values.begruendung;
    await this._run("set_tagestyp", data);
    if (!this._error) this._message = esc(this.t("saved"));
    await this._load();
    this._render();
  }

  async _export() {
    const values = this._values();
    this._exportFrom = values.von;
    this._exportTo = values.bis;
    const response = await this._run("export", { von: values.von, bis: values.bis }, true);
    if (response) {
      const files = (response.dateien || []).map((file) => `<li>${esc(file)}</li>`).join("");
      this._message = `${esc(this.t("exported"))}<ul class="files">${files}</ul>`;
    }
    this._render();
  }
}

// ---------------------------------------------------------------------------
// Tax card
// ---------------------------------------------------------------------------
const TAX_DAY_KEYS = [
  "home_office_days",
  "office_days",
  "business_trip_days",
  "vacation_days",
  "sick_days",
];
const TAX_AMOUNT_KEYS = [
  "home_office_allowance",
  "commute_allowance",
  "flat_rate_value",
  "single_trip_value",
  "difference",
];

const TAX_TRAVEL_KEYS = ["business_trips", "meal_allowance"];
// the end of a three-month limit is highlighted this many days before
const LIMIT_WARNING_DAYS = 14;

class ArbeitszeitTaxCard extends ArbeitszeitBaseCard {
  static getStubConfig() {
    return { year: "current" };
  }

  _configChanged() {
    const year = this._config.year || "current";
    if (!["current", "previous"].includes(year)) {
      throw new Error("year: current | previous");
    }
    this._prefix = `tax_${year}.`;
  }

  _keys() {
    return [
      "company_car_trips",
      "remaining_trips",
      ...TAX_DAY_KEYS,
      ...TAX_AMOUNT_KEYS,
      ...TAX_TRAVEL_KEYS,
    ].map((key) => this._prefix + key);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  getCardSize() {
    return 7;
  }

  _render() {
    const key = (name) => this._prefix + name;
    const trips = this.stateOf(key("company_car_trips"));
    const year = trips?.attributes?.jahr ?? "";
    const limit = Number(trips?.attributes?.grenze ?? 180);
    const count = Number(trips?.state);
    const valid = !Number.isNaN(count);
    const warn = Number(this._config.warning ?? limit - 30);
    const color = !valid
      ? "var(--disabled-color, #bdbdbd)"
      : count >= limit
        ? "var(--error-color, #db4437)"
        : count >= warn
          ? "var(--warning-color, #ffa600)"
          : "var(--success-color, #43a047)";
    const percent = valid ? Math.min(100, (count / limit) * 100) : 0;
    const remaining = valid ? Math.max(0, limit - count) : null;

    const row = (name, value) => `<div class="row clickable" data-info="${esc(key(name))}">
      <div class="grow">${esc(this.t(name))}</div><div class="value">${value}</div></div>`;
    const homeOffice = this.stateOf(key("home_office_days"));
    const days = TAX_DAY_KEYS.map((name) => {
      const state = this.stateOf(key(name));
      if (!state) return "";
      let value = esc(state.state);
      if (name === "home_office_days" && homeOffice?.attributes?.hoechstens) {
        value += ` / ${esc(homeOffice.attributes.hoechstens)}`;
      }
      return row(name, value);
    }).join("");
    const amounts = TAX_AMOUNT_KEYS.map((name) => {
      const state = this.stateOf(key(name));
      if (!state) return "";
      let html = row(name, esc(fmtEuro(this._hass, state.state)));
      if (name === "flat_rate_value" && state.attributes?.hochrechnung_jahr !== undefined) {
        html += `<div class="row clickable" data-info="${esc(key(name))}">
          <div class="grow">${esc(this.t("flat_rate_year"))}</div>
          <div class="value">${esc(fmtEuro(this._hass, state.attributes.hochrechnung_jahr))}</div></div>`;
      }
      return html;
    }).join("");

    const travel = this._renderTravel(row, key);

    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}
        .gauge { margin: 4px 0 16px; cursor: pointer; }
        .gauge .numbers { display: flex; align-items: baseline; gap: 8px; }
        .gauge .big { font-size: 2em; font-weight: 500; font-variant-numeric: tabular-nums; }
        .bar { position: relative; height: 10px; border-radius: 5px; margin-top: 6px;
          background: var(--secondary-background-color); overflow: hidden; }
        .bar .fill { position: absolute; inset: 0 auto 0 0; border-radius: 5px; }
        .bar .mark { position: absolute; top: 0; bottom: 0; width: 2px;
          background: var(--warning-color, #ffa600); opacity: 0.6; }
        h3 { font-size: 1em; font-weight: 500; margin: 12px 0 4px; }
        .row.sub { padding: 2px 0 2px 16px; border-bottom: none; }
        .restart { padding-left: 16px; }
        .disclaimer { margin-top: 12px; font-size: 0.8em; }
      </style>
      <ha-card>
        <div class="header"><ha-icon icon="mdi:scale-balance"></ha-icon>
          <span class="name">${esc(this._config.title || `${this.t("tax")} ${year}`)}</span></div>
        <div class="gauge" data-info="${esc(key("company_car_trips"))}">
          <div class="numbers"><span class="big">${valid ? count : "–"}</span>
            <span class="muted">/ ${limit} ${esc(this.t("trips"))}</span></div>
          <div class="bar"><div class="fill" style="width:${percent}%;background:${color}"></div>
            <div class="mark" style="left:${Math.min(100, (warn / limit) * 100)}%"></div></div>
          <div class="muted">${
            remaining === null
              ? ""
              : remaining === 0
                ? esc(this.t("limit_reached", { limit }))
                : esc(this.t("remaining", { n: remaining, limit }))
          }</div>
        </div>
        <h3>${esc(this.t("days"))}</h3>${days}
        <h3>${esc(this.t("amounts"))}</h3>${amounts}
        ${travel}
        <div class="disclaimer muted">${esc(this.t("disclaimer"))}</div>
      </ha-card>`;
    this.shadowRoot.querySelectorAll("[data-info]").forEach((node) =>
      node.addEventListener("click", () => this._moreInfo(node.dataset.info))
    );
  }

  _renderTravel(row, key) {
    const trips = this.stateOf(key("business_trips"));
    const meals = this.stateOf(key("meal_allowance"));
    if (!trips || !meals) return "";
    const ta = trips.attributes || {};
    const ma = meals.attributes || {};
    const euro = (value) => esc(fmtEuro(this._hass, value));
    const sub = (name, label, value) => `<div class="row clickable sub" data-info="${esc(
      key(name)
    )}"><div class="grow muted">${esc(label)}</div><div class="value muted">${value}</div></div>`;
    let html = `<h3>${esc(this.t("travel"))}</h3>`;
    html += row(
      "business_trips",
      `${esc(trips.state)} <span class="muted">(${esc(
        this.t("trips_split", { single: ta.eintaegig ?? 0, multi: ta.mehrtaegig ?? 0 })
      )})</span>`
    );
    html += row("meal_allowance", euro(meals.state));
    if (Number(ma.kuerzungen) > 0) {
      html += sub("meal_allowance", this.t("meal_cut"), `−${euro(ma.kuerzungen)}`);
    }
    html += sub("meal_allowance", this.t("meal_reimbursed"), euro(ma.erstattet));
    html += sub("meal_allowance", this.t("meal_deductible"), euro(ma.absetzbar));
    if (Number(ta.tage_dreimonatsfrist_abgelaufen) > 0) {
      html += sub(
        "business_trips",
        this.t("limit_days"),
        esc(ta.tage_dreimonatsfrist_abgelaufen)
      );
    }
    for (const limit of ta.dreimonatsfristen || []) html += this._renderLimit(limit);
    if (ta.laufende_reise_seit) {
      const since = fmtClock(this._hass, ta.laufende_reise_seit);
      const date = fmtDate(this._hass, String(ta.laufende_reise_seit).slice(0, 10));
      html += `<div class="muted">${esc(this.t("trip_open_since", { start: `${date} ${since}` }))}</div>`;
    }
    return html;
  }

  /** Three-month limit at one place: last day with an allowance. */
  _renderLimit(limit) {
    const date = (iso) => {
      const [year, month, day] = String(iso).split("-");
      return new Intl.DateTimeFormat(numberLocale(this._hass), {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(Date.UTC(year, month - 1, day)));
    };
    const over = limit.abgelaufen;
    const days = (new Date(limit.ende) - new Date(todayIso(this._hass))) / 86400000;
    const color = over ? "var(--error-color, #db4437)" : "var(--warning-color, #ffa600)";
    const style = over || days <= LIMIT_WARNING_DAYS ? ` style="color: ${color}"` : "";
    const text = this.t(over ? "limit_over" : "limit_until", { date: date(limit.ende) });
    const restart = over
      ? `<div class="muted restart">${esc(
          this.t("limit_restart", { date: date(limit.neubeginn_ab) })
        )}</div>`
      : "";
    return `<div class="row sub" data-limit><div class="grow muted">${esc(
      this.t("limit", { place: limit.ort })
    )}</div><div class="value"${style}>${esc(text)}</div></div>${restart}`;
  }
}

// ---------------------------------------------------------------------------
// Settings card: the options of the integration, grouped in tiles
// ---------------------------------------------------------------------------
// Only native form controls: the internal form elements of the frontend are
// not part of a public API (and change with the scoped element registry).
const SECTION_ICONS = {
  "general.person": "mdi:account-outline",
  "general.notifications": "mdi:bell-outline",
  "general.dashboard": "mdi:view-dashboard-outline",
  "worktime.target": "mdi:coffee-outline",
  "worktime.workdays": "mdi:calendar-week",
  "worktime.absence": "mdi:beach",
  "detection.laptop": "mdi:laptop",
  "detection.office": "mdi:office-building-marker-outline",
  "detection.business_trip": "mdi:train-car",
  "car_tax.car": "mdi:car-outline",
  "actions.homeoffice": "mdi:home-account",
  "actions.office": "mdi:office-building",
  "actions.business_trip": "mdi:train-car",
};
const TAX_TILE = "tax_years";

function selectorOf(field) {
  const [type, config] = Object.entries(field.selector || { text: {} })[0];
  return { type, config: config || {} };
}

function digitsOf(step) {
  const text = String(step ?? 1);
  return text.includes(".") ? text.split(".")[1].length : 0;
}

function entityName(hass, entityId) {
  const state = hass.states[entityId];
  return state?.attributes?.friendly_name || entityId;
}

function entityMatches(entityId, state, config) {
  const domain = entityId.split(".")[0];
  const domains = [].concat(config.domain || []);
  if (domains.length && !domains.includes(domain)) return false;
  const classes = [].concat(config.device_class || []);
  if (classes.length && !classes.includes(state?.attributes?.device_class)) return false;
  return true;
}

class ArbeitszeitSettingsCard extends ArbeitszeitBaseCard {
  static getStubConfig() {
    return {};
  }

  constructor() {
    super();
    this._settings = null;
    this._edit = null; // section id or "tax_year:<year>"
    this._draft = {};
    this._own = {}; // text typed into a multiple select, not added yet
    this._errors = {};
    this._notes = {}; // tile id → {text, error}
    this._quickErrors = {};
    this._extraYears = [];
    this._busy = false;
    this._sub = null;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  getCardSize() {
    return 12;
  }

  connectedCallback() {
    super.connectedCallback();
    if (this._hass) this._subscribe();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._unsubscribe();
  }

  _needsRender(old, hass) {
    if (!this._sub) this._subscribe();
    else if (old && language(old) !== language(hass)) this._resubscribe();
    return !old || old.locale !== hass.locale;
  }

  // --- data -----------------------------------------------------------------
  _subscribe() {
    if (this._sub || !this._hass) return;
    const lang = language(this._hass);
    const sub = this._hass.connection.subscribeMessage(
      (payload) => {
        this._settings = payload;
        this._loadError = null;
        this._schedule();
      },
      { type: `${DOMAIN}/subscribe_settings`, language: lang, extra_years: this._extraYears }
    );
    this._sub = sub;
    sub.catch((err) => {
      if (this._sub !== sub) return;
      this._sub = null;
      this._loadError = errorText(err);
      this._schedule();
    });
  }

  _unsubscribe() {
    const sub = this._sub;
    this._sub = null;
    sub?.then((unsub) => unsub()).catch(() => {});
  }

  _resubscribe() {
    this._unsubscribe();
    this._subscribe();
  }

  _section(id) {
    if (id?.startsWith("tax_year:")) {
      return this._settings.tax_years.find((year) => year.id === id);
    }
    return this._settings.sections.find((section) => section.id === id);
  }

  get _canEdit() {
    return Boolean(this._settings?.can_edit);
  }

  // --- values ---------------------------------------------------------------
  _display(field, value) {
    const { type, config } = selectorOf(field);
    if (value === undefined || value === null || value === "" ||
        (Array.isArray(value) && !value.length)) return "–";
    switch (type) {
      case "entity":
        return [].concat(value).map((id) => entityName(this._hass, id)).join(", ");
      case "number": {
        const unit = config.unit_of_measurement ? ` ${config.unit_of_measurement}` : "";
        const number = new Intl.NumberFormat(numberLocale(this._hass), {
          maximumFractionDigits: digitsOf(config.step),
        }).format(Number(value));
        return `${number}${unit}`;
      }
      case "boolean":
        return this.t(value ? "on" : "off");
      case "time":
        return String(value).slice(0, 5);
      case "select": {
        const labels = Object.fromEntries((field.options || []).map((o) => [o.value, o.label]));
        return [].concat(value).map((v) => labels[v] ?? v).join(", ");
      }
      default:
        return String(value);
    }
  }

  _readValue(field, node) {
    const { type, config } = selectorOf(field);
    if (type === "boolean") return node.checked;
    const raw = node.value;
    if (raw === "") return null;
    if (type === "number") return Number(raw);
    if (type === "time") return raw.length === 5 ? `${raw}:00` : raw;
    return raw;
  }

  // --- controls -------------------------------------------------------------
  _control(field, value, prefix, disabled) {
    const { type, config } = selectorOf(field);
    const name = esc(field.name);
    const dis = disabled ? "disabled" : "";
    const attr = `data-${prefix}="${name}" ${dis}`;
    if (type === "boolean") {
      return `<input type="checkbox" class="switch" ${attr} ${value ? "checked" : ""}>`;
    }
    if (type === "number") {
      const unit = config.unit_of_measurement
        ? `<span class="unit">${esc(config.unit_of_measurement)}</span>` : "";
      return `<span class="with-unit"><input type="number" ${attr}
        min="${esc(config.min ?? "")}" max="${esc(config.max ?? "")}" step="${esc(config.step ?? "any")}"
        value="${esc(value ?? "")}">${unit}</span>`;
    }
    if (type === "time") {
      return `<input type="time" ${attr} value="${esc(String(value ?? "").slice(0, 5))}">`;
    }
    if (type === "select" && config.multiple) {
      const selected = new Set([].concat(value || []));
      const known = field.options || [];
      const own = config.custom_value
        ? [...selected].filter((v) => !known.some((o) => o.value === v))
        : [];
      const add = config.custom_value
        ? `<div class="own"><input type="text" data-${prefix}-own="${name}" ${dis}
            value="${esc(this._own[field.name] ?? "")}"
            placeholder="${esc(this.t("custom_day"))}" aria-label="${esc(field.label)}">
          <button type="button" class="icon" data-${prefix}-own-add="${name}" ${dis}
            title="${esc(this.t("add_value"))}"><ha-icon icon="mdi:plus"></ha-icon></button></div>`
        : "";
      return `<div class="chips">${[...known, ...own.map((v) => ({ value: v, label: v }))]
        .map((o) => `<button type="button" class="chip-toggle ${selected.has(o.value) ? "on" : ""}"
          data-${prefix}-multi="${name}" data-value="${esc(o.value)}" ${dis}
          aria-pressed="${selected.has(o.value)}">${esc(o.label)}</button>`)
        .join("")}</div>${add}`;
    }
    if (type === "select" && config.custom_value) {
      const list = `${prefix}-${name}-list`;
      return `<input type="text" list="${list}" ${attr} value="${esc(value ?? "")}">
        <datalist id="${list}">${(field.options || [])
          .map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("")}</datalist>`;
    }
    if (type === "select") {
      const options = (field.options || [])
        .map((o) => `<option value="${esc(o.value)}" ${o.value === value ? "selected" : ""}>
          ${esc(o.label)}</option>`).join("");
      return `<select ${attr}>${options}</select>`;
    }
    if (type === "entity" && config.multiple) {
      const chosen = [].concat(value || []);
      const chips = chosen.map((id) => `<span class="chip">${esc(entityName(this._hass, id))}
        <button type="button" class="icon" data-${prefix}-drop="${name}" data-value="${esc(id)}"
          title="${esc(this.t("remove"))}" ${dis}><ha-icon icon="mdi:close"></ha-icon></button></span>`);
      return `<div class="chips">${chips.join("")}</div>
        <select data-${prefix}-add="${name}" ${dis}>
          <option value="">${esc(this.t("add_entity"))}</option>
          ${this._entityOptions(config, null, chosen)}</select>`;
    }
    if (type === "entity") {
      return `<select ${attr}><option value="">${esc(this.t("choose"))}</option>
        ${this._entityOptions(config, value, [])}</select>`;
    }
    return `<input type="text" ${attr} value="${esc(value ?? "")}">`;
  }

  _entityOptions(config, selected, exclude) {
    const ids = Object.keys(this._hass.states)
      .filter((id) => entityMatches(id, this._hass.states[id], config) && !exclude.includes(id));
    if (selected && !ids.includes(selected)) ids.push(selected);
    return ids
      .map((id) => [id, entityName(this._hass, id)])
      .sort((a, b) => a[1].localeCompare(b[1]))
      .map(([id, name]) => `<option value="${esc(id)}" ${id === selected ? "selected" : ""}>
        ${esc(name === id ? id : `${name} (${id})`)}</option>`)
      .join("");
  }

  _fieldRow(field, value, prefix, disabled, error, hint) {
    const { type } = selectorOf(field);
    const inline = type === "boolean";
    return `<div class="field ${inline ? "inline" : ""} ${error ? "invalid" : ""}">
      <label class="label" >${esc(field.label)}</label>
      <div class="control">${this._control(field, value, prefix, disabled)}</div>
      ${field.description ? `<div class="help">${esc(field.description)}</div>` : ""}
      ${hint ? `<div class="help">${esc(hint)}</div>` : ""}
      ${error ? `<div class="error">${esc(error)}</div>` : ""}
    </div>`;
  }

  // --- rendering ------------------------------------------------------------
  _render() {
    if (!this._settings) {
      this.shadowRoot.innerHTML = `<style>${BASE_STYLE}</style><ha-card>
        <div class="header"><ha-icon icon="mdi:cog-outline"></ha-icon>
          <span class="name">${esc(this._config.title || this.t("settings"))}</span></div>
        <div class="${this._loadError ? "error" : "muted"}">${esc(this._loadError || this.t("loading"))}</div>
      </ha-card>`;
      return;
    }
    // one group per page of the options dialog; the tiles flow into columns
    const pages = [];
    for (const section of this._settings.sections) {
      let group = pages[pages.length - 1];
      if (group?.page !== section.page) {
        group = { page: section.page, title: section.page_title, tiles: [] };
        pages.push(group);
      }
      group.tiles.push(this._renderTile(section));
    }
    const groups = pages.map((group) => {
      if (group.page === "car_tax") group.tiles.push(this._renderTaxYears());
      return `<h3>${esc(group.title)}</h3><div class="group">${group.tiles.join("")}</div>`;
    });

    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}${SETTINGS_STYLE}</style>
      <ha-card>
        <div class="header"><ha-icon icon="mdi:cog-outline"></ha-icon>
          <span class="name">${esc(this._config.title || this.t("settings"))}</span></div>
        ${this._canEdit ? "" : `<div class="readonly muted"><ha-icon icon="mdi:lock-outline"></ha-icon>
          ${esc(this.t("read_only"))}</div>`}
        ${this._renderQuick()}
        ${groups.join("")}
        <div class="footer muted">${esc(this.t("options_hint"))}</div>
      </ha-card>`;
    this._bind();
  }

  _renderQuick() {
    const rows = this._settings.quick
      .map(({ section, name }) => {
        const sec = this._section(section);
        const field = sec?.fields.find((f) => f.name === name);
        if (!field) return "";
        return this._fieldRow(field, sec.values[name], "quick", !this._canEdit,
          this._quickErrors[name]);
      })
      .join("");
    const reached = this._settings.live?.target_reached;
    return `<div class="quick">
      <div class="quick-head"><ha-icon icon="mdi:star-outline"></ha-icon>${esc(this.t("frequent"))}</div>
      <div class="quick-grid">${rows}</div>
      ${reached ? `<div class="preview"><ha-icon icon="mdi:flag-checkered"></ha-icon>
        ${esc(this.t("target_today", { time: fmtClock(this._hass, reached) }))}</div>` : ""}
    </div>`;
  }

  _liveLine(section) {
    const live = this._settings.live || {};
    if (section.id === "detection.laptop") {
      if (!live.laptop) return "";
      return this.t("laptop_now", {
        state: live.laptop.state ?? "–",
        time: live.laptop.since ? fmtClock(this._hass, live.laptop.since) : "–",
      });
    }
    if (section.id === "detection.office" && live.office_zone) {
      if (!live.office_zone.exists) return this.t("zone_missing");
      return live.office_zone.inside
        ? this.t("in_zone")
        : this.t("not_in_zone", { state: live.office_zone.person_state ?? "–" });
    }
    if (section.id === "detection.business_trip" && live.trip_calendar) {
      return this.t(live.trip_calendar.exists ? "calendar_found" : "calendar_missing");
    }
    return "";
  }

  _renderTile(section) {
    const editing = this._edit === section.id;
    const icon = SECTION_ICONS[section.id] || "mdi:cog-outline";
    const live = this._liveLine(section);
    const warning = section.id === "worktime.absence" &&
      this._settings.live?.holiday_source === false ? this.t("no_holiday_source") : "";
    const note = this._notes[section.id];
    const extra = [];
    if (section.id === "general.notifications" && this._canEdit) {
      extra.push(`<button data-test ${this._busy ? "disabled" : ""}>
        <ha-icon icon="mdi:send-outline"></ha-icon>${esc(this.t("test_send"))}</button>`);
    }
    if (section.id === "general.dashboard" && section.values.dashboard_path) {
      extra.push(`<a class="link" href="${esc(section.values.dashboard_path)}">
        ${esc(this.t("open_dashboard"))}</a>`);
    }
    const body = editing
      ? this._renderForm(section)
      : `<dl class="summary">${section.fields
          .map((f) => `<dt>${esc(f.label)}</dt><dd>${esc(this._display(f, section.values[f.name]))}</dd>`)
          .join("")}</dl>`;
    return `<div class="tile ${editing ? "editing" : ""}" data-tile="${esc(section.id)}">
      <div class="tile-head"><ha-icon icon="${icon}"></ha-icon>
        <span class="title">${esc(section.title)}</span>
        ${this._canEdit && !editing ? `<button data-edit="${esc(section.id)}">
          <ha-icon icon="mdi:pencil-outline"></ha-icon>${esc(this.t("edit"))}</button>` : ""}
      </div>
      ${section.description && editing ? `<div class="help">${esc(section.description)}</div>` : ""}
      ${warning ? `<div class="live warning"><ha-icon icon="mdi:alert-outline"></ha-icon>
        <span>${esc(warning)}</span></div>` : ""}
      ${live ? `<div class="live"><ha-icon icon="mdi:access-point"></ha-icon>${esc(live)}</div>` : ""}
      ${body}
      ${extra.length ? `<div class="buttons">${extra.join("")}</div>` : ""}
      ${note ? `<div class="${note.error ? "error" : "ok"}">${esc(note.text)}</div>` : ""}
    </div>`;
  }

  _renderForm(section) {
    const isTax = section.id.startsWith("tax_year:");
    const fields = section.fields
      .map((field) => {
        const hint = isTax && section.defaults
          ? this.t("default_value", { value: this._display(field, section.defaults[field.name]) })
          : null;
        return this._fieldRow(field, this._draft[field.name], "field", this._busy,
          this._errors[field.name], hint);
      })
      .join("");
    const preview = section.id === "worktime.target" ? `<div class="preview" data-preview></div>` : "";
    return `<div class="form-grid" data-form>${fields}</div>
      ${preview}
      ${this._errors.base ? `<div class="error">${esc(this._errors.base)}</div>` : ""}
      <div class="buttons">
        <button class="primary" data-submit ${this._busy ? "disabled" : ""}>${esc(this.t("save"))}</button>
        ${isTax ? `<button data-reset ${this._busy ? "disabled" : ""}>${esc(this.t("reset_default"))}</button>` : ""}
        <button data-close>${esc(this.t("cancel"))}</button>
      </div>`;
  }

  _renderTaxYears() {
    const years = this._settings.tax_years || [];
    const editing = years.find((year) => year.id === this._edit);
    const note = this._notes[TAX_TILE];
    const rows = years
      .map((year) => `<div class="row">
        <div class="grow">${esc(year.year)}</div>
        <span class="chip ${year.custom ? "on" : ""}">${esc(this.t(year.custom ? "custom" : "default"))}</span>
        ${this._canEdit ? `<button data-edit="${esc(year.id)}" ${editing ? "disabled" : ""}>
          <ha-icon icon="mdi:pencil-outline"></ha-icon>${esc(this.t("edit"))}</button>` : ""}
      </div>`)
      .join("");
    const add = this._canEdit && !editing
      ? `<div class="buttons"><input type="number" data-new-year min="2020" max="2100"
          placeholder="${esc(new Date().getFullYear() + 1)}">
          <button data-add-year><ha-icon icon="mdi:plus"></ha-icon>${esc(this.t("add_year"))}</button></div>`
      : "";
    return `<div class="tile ${editing ? "editing" : ""}" data-tile="${TAX_TILE}">
      <div class="tile-head"><ha-icon icon="mdi:scale-balance"></ha-icon>
        <span class="title">${esc(this.t("tax_years"))}</span></div>
      ${editing ? `<div class="subtitle">${esc(editing.title)}</div>
        <div class="help">${esc(editing.description)}</div>${this._renderForm(editing)}` : rows}
      ${add}
      ${note ? `<div class="${note.error ? "error" : "ok"}">${esc(note.text)}</div>` : ""}
    </div>`;
  }

  // --- events ---------------------------------------------------------------
  _bind() {
    const root = this.shadowRoot;
    const on = (selector, event, handler) =>
      root.querySelectorAll(selector).forEach((node) => node.addEventListener(event, (ev) => handler(node, ev)));

    on("[data-edit]", "click", (node) => this._openForm(node.dataset.edit));
    on("[data-close]", "click", () => this._closeForm());
    on("[data-submit]", "click", () => this._save());
    on("[data-reset]", "click", () => this._resetTaxYear());
    on("[data-test]", "click", () => this._sendTest());
    on("[data-add-year]", "click", () => this._addYear());

    const field = (name) => this._section(this._edit)?.fields.find((f) => f.name === name);
    on("[data-field]", "change", (node) => {
      const f = field(node.dataset.field);
      if (!f) return;
      this._draft[f.name] = this._readValue(f, node);
      this._preview();
    });
    on("[data-field]", "input", (node) => {
      const f = field(node.dataset.field);
      if (f) this._draft[f.name] = this._readValue(f, node);
    });
    on("[data-field-multi]", "click", (node) => {
      const name = node.dataset.fieldMulti;
      const values = new Set([].concat(this._draft[name] || []));
      if (values.has(node.dataset.value)) values.delete(node.dataset.value);
      else values.add(node.dataset.value);
      const order = (field(name)?.options || []).map((o) => o.value);
      this._draft[name] = [
        ...order.filter((v) => values.has(v)),
        ...[...values].filter((v) => !order.includes(v)),
      ];
      this._schedule();
    });
    on("[data-field-own-add]", "click", () => {
      this._takeOwnValues();
      this._schedule();
    });
    on("[data-field-own]", "input", (node) => {
      this._own[node.dataset.fieldOwn] = node.value; // kept when the card renders again
    });
    on("[data-field-own]", "keydown", (node, ev) => {
      if (ev.key !== "Enter") return;
      this._takeOwnValues();
      this._schedule();
    });
    on("[data-field-add]", "change", (node) => {
      const name = node.dataset.fieldAdd;
      if (!node.value) return;
      this._draft[name] = [...[].concat(this._draft[name] || []), node.value];
      this._schedule();
    });
    on("[data-field-drop]", "click", (node) => {
      const name = node.dataset.fieldDrop;
      this._draft[name] = [].concat(this._draft[name] || []).filter((v) => v !== node.dataset.value);
      this._schedule();
    });

    // quick settings are saved right away
    const quickField = (name) => {
      const ref = this._settings.quick.find((q) => q.name === name);
      const section = ref && this._section(ref.section);
      return section && [section, section.fields.find((f) => f.name === name)];
    };
    on("[data-quick]", "change", (node) => {
      const [section, f] = quickField(node.dataset.quick) || [];
      if (f) this._saveQuick(section, f.name, this._readValue(f, node));
    });
    on("[data-quick-multi]", "click", (node) => {
      const [section, f] = quickField(node.dataset.quickMulti) || [];
      if (!f) return;
      const values = new Set([].concat(section.values[f.name] || []));
      if (values.has(node.dataset.value)) values.delete(node.dataset.value);
      else values.add(node.dataset.value);
      this._saveQuick(section, f.name, f.options.map((o) => o.value).filter((v) => values.has(v)));
    });
    if (this._edit === "worktime.target") this._preview();
  }

  _openForm(id) {
    const section = this._section(id);
    if (!section) return;
    this._edit = id;
    this._draft = { ...section.values };
    this._own = {};
    this._errors = {};
    this._notes = {};
    this._schedule();
  }

  _closeForm() {
    this._edit = null;
    this._draft = {};
    this._errors = {};
    this._schedule();
  }

  _tileOf(id) {
    return id.startsWith("tax_year:") ? TAX_TILE : id;
  }

  async _update(section, values) {
    return this._hass.callWS({
      type: `${DOMAIN}/settings/update`,
      section,
      values,
      language: language(this._hass),
      // keep added years (not saved yet) in the returned settings
      extra_years: this._extraYears,
    });
  }

  // Values typed into a multiple select but not added yet
  _takeOwnValues() {
    for (const [name, text] of Object.entries(this._own)) {
      const value = text.trim();
      const values = [].concat(this._draft[name] || []);
      if (value && !values.includes(value)) this._draft[name] = [...values, value];
    }
    this._own = {};
  }

  async _save(values = null) {
    const id = this._edit;
    const section = this._section(id);
    if (!section || this._busy) return;
    if (!values) this._takeOwnValues();
    const payload = {};
    for (const field of section.fields) payload[field.name] = (values || this._draft)[field.name] ?? null;
    this._busy = true;
    this._schedule();
    try {
      const result = await this._update(id, payload);
      if (Object.keys(result.errors || {}).length) {
        this._errors = result.errors;
      } else {
        if (result.settings) this._settings = result.settings;
        this._edit = null;
        this._draft = {};
        this._errors = {};
        this._notes[this._tileOf(id)] = { text: this.t(result.saved ? "saved" : "no_change") };
      }
    } catch (err) {
      this._errors = { base: errorText(err) };
    }
    this._busy = false;
    this._schedule();
  }

  _resetTaxYear() {
    const section = this._section(this._edit);
    if (section?.defaults) this._save(section.defaults);
  }

  async _saveQuick(section, name, value) {
    this._quickErrors = {};
    try {
      const result = await this._update(section.id, { [name]: value });
      if (Object.keys(result.errors || {}).length) {
        this._quickErrors = { [name]: result.errors[name] || Object.values(result.errors)[0] };
      } else if (result.settings) {
        this._settings = result.settings;
      }
    } catch (err) {
      this._quickErrors = { [name]: errorText(err) };
    }
    this._schedule();
  }

  async _sendTest() {
    const tile = "general.notifications";
    const service = this._edit === tile ? this._draft.notify_service : undefined;
    this._busy = true;
    this._schedule();
    try {
      const message = { type: `${DOMAIN}/settings/test_notification`, language: language(this._hass) };
      if (service) message.service = service;
      const result = await this._hass.callWS(message);
      this._notes[tile] = { text: this.t("test_sent", { service: result.service }) };
    } catch (err) {
      this._notes[tile] = {
        text: err?.code === "no_notify_service" ? this.t("no_notify_service") : errorText(err),
        error: true,
      };
    }
    this._busy = false;
    this._schedule();
  }

  _addYear() {
    const input = this.shadowRoot.querySelector("[data-new-year]");
    const year = Number(input?.value || new Date().getFullYear() + 1);
    if (!Number.isInteger(year) || year < 2020 || year > 2100) {
      this._notes[TAX_TILE] = { text: this.t("year_invalid"), error: true };
      this._schedule();
      return;
    }
    if (!this._extraYears.includes(year)) this._extraYears = [...this._extraYears, year];
    this._pendingYear = `tax_year:${year}`;
    const open = () => {
      if (this._section(this._pendingYear)) {
        this._openForm(this._pendingYear);
        this._pendingYear = null;
        return true;
      }
      return false;
    };
    if (!open()) {
      const previous = this._settings;
      this._resubscribe();
      const wait = () => {
        if (this._settings !== previous && open()) return;
        if (this._pendingYear) setTimeout(wait, 50);
      };
      setTimeout(wait, 0);
    }
  }

  _preview() {
    if (this._edit !== "worktime.target") return;
    clearTimeout(this._previewTimer);
    this._previewTimer = setTimeout(async () => {
      const node = this.shadowRoot.querySelector("[data-preview]");
      if (!node) return;
      const values = {};
      for (const [key, value] of Object.entries(this._draft)) {
        if (value !== null && value !== undefined) values[key] = value;
      }
      try {
        const result = await this._hass.callWS({ type: `${DOMAIN}/settings/preview`, values });
        const parts = [this.t("presence", { time: fmtMinutes(result.presence_minutes ?? 0) })];
        if (result.reached_at) {
          let text = this.t("target_today", { time: fmtClock(this._hass, result.reached_at) });
          if (result.break_minutes) text += ` (${this.t("break_incl", { n: result.break_minutes })})`;
          parts.unshift(text);
        }
        node.textContent = `→ ${parts.join(" · ")}`;
      } catch (err) {
        node.textContent = "";
      }
    }, 250);
  }
}

const SETTINGS_STYLE = `
  h3 { font-size: 0.95em; font-weight: 500; margin: 20px 0 8px; color: var(--secondary-text-color);
    text-transform: uppercase; letter-spacing: 0.04em; }
  .readonly { display: flex; align-items: center; gap: 6px; margin-bottom: 12px; }
  .readonly ha-icon { --mdc-icon-size: 18px; }
  .quick { border-radius: 12px; padding: 12px; background: var(--secondary-background-color); }
  .quick-head { display: flex; align-items: center; gap: 6px; font-weight: 500; margin-bottom: 8px; }
  .quick-head ha-icon, .preview ha-icon, .live ha-icon { --mdc-icon-size: 18px; }
  .quick-grid, .form-grid { display: grid; gap: 12px 16px;
    grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); }
  .quick .field .help { display: none; }
  .preview { display: flex; align-items: center; gap: 6px; margin-top: 10px;
    color: var(--primary-color); font-weight: 500; }
  .preview:empty { display: none; }
  .group { display: grid; gap: 10px; align-items: start;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr)); }
  .tile { border: 1px solid var(--divider-color); border-radius: 12px; padding: 12px; min-width: 0; }
  .tile.editing { border-color: var(--primary-color); grid-column: 1 / -1; }
  .tile-head { display: flex; align-items: center; gap: 8px; }
  .tile-head .title { flex: 1; font-weight: 500; }
  .tile-head ha-icon { color: var(--primary-color); }
  .subtitle { font-weight: 500; margin: 8px 0 2px; }
  .live { display: flex; align-items: center; gap: 6px; margin-top: 6px; font-size: 0.9em;
    color: var(--secondary-text-color); }
  .live.warning { color: var(--warning-color, #ffa600); }
  dl.summary { display: grid; grid-template-columns: minmax(40%, max-content) minmax(0, 1fr); gap: 2px 12px;
    margin: 8px 0 0; font-size: 0.9em; }
  dl.summary dt { color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; }
  dl.summary dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums;
    overflow-wrap: anywhere; }
  .form-grid { margin-top: 10px; }
  .field { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .field.inline { flex-direction: row; flex-wrap: wrap; align-items: center; }
  .field.inline .label { flex: 1; }
  .field.inline .help, .field.inline .error { flex-basis: 100%; }
  .field .label { font-size: 0.85em; color: var(--secondary-text-color); }
  .field.invalid input, .field.invalid select { border-color: var(--error-color, #db4437); }
  .field .error { margin-top: 0; font-size: 0.85em; }
  .control { display: flex; flex-direction: column; gap: 6px; }
  .control input:not([type=checkbox]), .control select { width: 100%; }
  .with-unit { display: flex; align-items: center; gap: 6px; }
  .with-unit .unit { color: var(--secondary-text-color); font-size: 0.9em; }
  .help { font-size: 0.8em; color: var(--secondary-text-color); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chips:empty { display: none; }
  .own { display: flex; align-items: center; gap: 4px; margin-top: 6px; }
  .own input { max-width: 110px; }
  .chip { display: inline-flex; align-items: center; gap: 2px; }
  .chip button.icon ha-icon { --mdc-icon-size: 14px; }
  button.chip-toggle { padding: 4px 10px; font-size: 0.85em; }
  button.chip-toggle.on { background: var(--primary-color); color: var(--text-primary-color, #fff);
    border-color: var(--primary-color); }
  input.switch { appearance: none; -webkit-appearance: none; width: 36px; height: 20px;
    border-radius: 10px; padding: 0; position: relative; cursor: pointer; border: none;
    background: var(--disabled-color, #bdbdbd); transition: background 0.15s; flex: none; }
  input.switch::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px;
    height: 16px; border-radius: 50%; background: #fff; transition: left 0.15s; }
  input.switch:checked { background: var(--primary-color); }
  input.switch:checked::after { left: 18px; }
  input.switch:disabled { cursor: default; opacity: 0.6; }
  [data-new-year] { width: 110px; }
  .ok { color: var(--success-color, #43a047); margin-top: 8px; font-size: 0.9em; }
  a.link { color: var(--primary-color); align-self: center; }
  .footer { margin-top: 12px; font-size: 0.8em; }
`;

// ---------------------------------------------------------------------------
// Registration
// ---------------------------------------------------------------------------
const CARDS = [
  ["arbeitszeit-steuer-entity-card", ArbeitszeitEntityCard, "Arbeitszeit: Standardkarte",
    "Any card with @key references instead of entity ids / Beliebige Karte mit @schlüssel"],
  ["arbeitszeit-steuer-status-card", ArbeitszeitStatusCard, "Arbeitszeit: Status",
    "Clocked in, today, target, stamp buttons / Eingestempelt, heute, Soll, Stempeln"],
  ["arbeitszeit-steuer-suggestions-card", ArbeitszeitSuggestionsCard, "Arbeitszeit: Vorschläge",
    "Answer open suggestions / Offene Vorschläge beantworten"],
  ["arbeitszeit-steuer-correction-card", ArbeitszeitCorrectionCard, "Arbeitszeit: Korrigieren",
    "Edit, add and remove sessions and breaks, day type, export / Sitzungen und Pausen korrigieren"],
  ["arbeitszeit-steuer-tax-card", ArbeitszeitTaxCard, "Arbeitszeit: Steuer",
    "180-trip gauge, days and amounts / 180-Fahrten-Anzeige, Tage und Beträge"],
  ["arbeitszeit-steuer-settings-card", ArbeitszeitSettingsCard, "Arbeitszeit: Einstellungen",
    "All settings of the integration / Alle Einstellungen der Integration"],
];

window.customCards = window.customCards || [];
for (const [tag, cls, name, description] of CARDS) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
  if (!window.customCards.some((card) => card.type === tag)) {
    window.customCards.push({ type: tag, name, description, preview: false,
      documentationURL: "https://github.com/thismado/Tax-Report#dashboard" });
  }
}

console.info(`%c ARBEITSZEIT-STEUER %c ${VERSION} `,
  "color:#fff;background:#3f51b5;font-weight:bold", "color:#3f51b5");
