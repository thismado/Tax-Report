/*
 * Arbeitszeit & Steuer – Lovelace cards.
 *
 * Plain web components without a build step. The cards never contain entity
 * ids: they refer to entities by the key of the integration ("work_today",
 * "tax_current.office_days" …) and resolve it through the WebSocket command
 * arbeitszeit_steuer/subscribe_entities (unique id → current entity id).
 * Renamed entity ids, other names, areas or languages keep working.
 */

const VERSION = "0.2.0";
const DOMAIN = "arbeitszeit_steuer";
const LOCATIONS = ["homeoffice", "office", "business_trip"];
const DAY_TYPES = ["homeoffice", "office", "business_trip", "vacation", "sick", "free"];
const LOCATION_ICONS = {
  homeoffice: "mdi:home-account",
  office: "mdi:office-building",
  business_trip: "mdi:airplane",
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
    homeoffice: "Homeoffice",
    office: "Büro",
    business_trip: "Dienstreise",
    vacation: "Urlaub",
    sick: "Krank",
    free: "Frei",
    automatic: "Automatisch",
    suggestions: "Vorschläge",
    no_suggestions: "Keine offenen Vorschläge.",
    ok: "OK",
    correction: "Korrigieren",
    tab_sessions: "Sitzungen",
    tab_day_type: "Tagestyp",
    tab_export: "Export",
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
    not_loaded: "Arbeitszeit & Steuer ist nicht geladen.",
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
    homeoffice: "Home office",
    office: "Office",
    business_trip: "Business trip",
    vacation: "Vacation",
    sick: "Sick",
    free: "Free",
    automatic: "Automatic",
    suggestions: "Suggestions",
    no_suggestions: "No open suggestions.",
    ok: "OK",
    correction: "Correct",
    tab_sessions: "Sessions",
    tab_day_type: "Day type",
    tab_export: "Export",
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
    not_loaded: "Arbeitszeit & Steuer is not loaded.",
  },
};

// English button labels of the suggestions (the backend sends German titles)
const ANSWER_LABELS_EN = {
  confirm: "Confirm",
  minus_15: "−15 min",
  plus_15: "+15 min",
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
        </div>`;

    this.shadowRoot.innerHTML = `
      <style>${BASE_STYLE}
        .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
        .stat { text-align: center; padding: 8px; border-radius: 8px;
          background: var(--secondary-background-color); cursor: pointer; }
        .stat .big { font-size: 1.5em; font-weight: 500; font-variant-numeric: tabular-nums; }
        .lines { margin-top: 12px; display: grid; gap: 4px; }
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
    this.shadowRoot.querySelectorAll("[data-start]").forEach((node) =>
      node.addEventListener("click", () =>
        this._call("start", { ort: node.dataset.start })
      )
    );
    this.shadowRoot
      .querySelector("[data-stop]")
      ?.addEventListener("click", () => this._call("stop", {}));
  }

  async _call(service, data) {
    const error = this.shadowRoot.querySelector(".error");
    try {
      await callService(this._hass, service, data);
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
// Correction card: sessions and breaks of a day, day type, export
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
  }

  _configChanged() {
    if (this._config.tab) this._tab = this._config.tab;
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
    const tabs = ["sessions", "day_type", "export"]
      .map(
        (tab) => `<button data-tab="${tab}" class="${tab === this._tab ? "primary" : ""}">
          ${esc(this.t(`tab_${tab}`))}</button>`
      )
      .join("");
    let body = "";
    if (this._tab === "export") body = this._renderExport();
    else if (!this._day) body = `<div class="muted">${esc(this.t("loading"))}</div>`;
    else if (this._tab === "day_type") body = this._renderDayType();
    else body = this._renderSessions();

    const dateBar =
      this._tab === "export"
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
      <span>${esc(this.t(day.day_type))}${day.holiday ? ` · ${esc(day.holiday)}` : ""}</span>
    </div>`;

    return `${rows.join("")}${sums}
      <div class="buttons">
        <button data-add><ha-icon icon="mdi:plus"></ha-icon>${esc(this.t("add_session"))}</button>
        <button data-add-break><ha-icon icon="mdi:coffee-outline"></ha-icon>${esc(
          this.t("add_break")
        )}</button>
      </div>${addForm}`;
  }

  _renderDayType() {
    const day = this._day;
    const manual = day.manual_day_type || "automatic";
    const options = ["automatic", ...DAY_TYPES]
      .map(
        (type) => `<option value="${type}" ${type === manual ? "selected" : ""}>${esc(
          this.t(type)
        )}</option>`
      )
      .join("");
    const car = day.company_car_used === true ? "ja" : day.company_car_used === false ? "nein" : "";
    return `<div class="muted">${esc(this.t("current"))}: ${esc(this.t(day.day_type))}${
      day.holiday ? ` · ${esc(this.t("holiday"))}: ${esc(day.holiday)}` : ""
    }</div>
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
    on("[data-close]", () => this._openForm(null));
    on("[data-submit]", () => this._submit());
    on("[data-save-day-type]", () => this._saveDayType());
    on("[data-export]", () => this._export());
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
        <div class="disclaimer muted">${esc(this.t("disclaimer"))}</div>
      </ha-card>`;
    this.shadowRoot.querySelectorAll("[data-info]").forEach((node) =>
      node.addEventListener("click", () => this._moreInfo(node.dataset.info))
    );
  }
}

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
