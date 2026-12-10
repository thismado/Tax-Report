/*
 * Browser test of the Lovelace cards with a mocked hass object.
 *
 * Run: node tests/frontend/cards.test.cjs  (needs the "playwright" package
 * and a Chromium; SCREENSHOT_DIR=… saves screenshots of all cards).
 */
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { chromium } = require("playwright");

const MODULE = path.join(
  __dirname, "..", "..", "custom_components", "arbeitszeit_steuer", "frontend",
  "arbeitszeit-steuer.js"
);
const SCREENSHOTS = process.env.SCREENSHOT_DIR;

const PAGE = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
  body { font-family: sans-serif; background: #f5f5f5; margin: 16px; width: 480px;
    --primary-color: #3f51b5; --text-primary-color: #fff; --secondary-text-color: #666;
    --primary-text-color: #212121; --divider-color: #ddd; --card-background-color: #fff;
    --secondary-background-color: #eee; }
  .slot { margin-bottom: 16px; }
</style></head><body><div id="cards"></div><script>
  customElements.define("ha-card", class extends HTMLElement {
    connectedCallback() { this.style.display = "block"; this.style.background = "#fff";
      this.style.borderRadius = "12px"; }
  });
  customElements.define("ha-icon", class extends HTMLElement {});
  customElements.define("test-tile-card", class extends HTMLElement {
    setConfig(config) { this.config = config; this.textContent = "tile:" + config.entity; }
    set hass(hass) { this._hass = hass; }
    getGridOptions() { return { columns: 6, rows: 1 }; }
  });
  window.loadCardHelpers = async () => ({
    createCardElement(config) {
      const el = document.createElement("test-tile-card");
      el.setConfig(config);
      return el;
    },
  });
  window.calls = [];
  window.mapListeners = [];
  window.serviceErrors = {};
</script></body></html>`;

const STATES = {
  "sensor.arbeitszeit_aktuelle_sitzung": {
    state: "2026-03-02T06:58:00+00:00",
    attributes: { ort: "office", sitzung_id: "open1", dauer_min: 150 },
  },
  "switch.arbeitszeit_arbeit_aktiv": { state: "on", attributes: {} },
  "sensor.arbeitszeit_heute": {
    state: "6.5",
    attributes: {
      sitzungen_text: "07:58–… Büro",
      dienstwagen_ankunft: "07:52",
      dienstwagen_abfahrt: null,
      tagestyp: "office",
      ueberschriebener_tagestyp: null,
    },
  },
  "sensor.arbeitszeit_soll_erreicht_um": {
    state: "2026-03-02T15:28:00+00:00",
    attributes: { erreicht: false, soll_min: 480 },
  },
  "sensor.arbeitszeit_saldo_woche": { state: "-1.25", attributes: {} },
  "binary_sensor.arbeitszeit_ausstempeln_vergessen": { state: "off", attributes: {} },
  "sensor.arbeitszeit_offene_vorschlage": {
    state: "1",
    attributes: {
      vorschlaege: [
        {
          id: "sug1", art: "start", ort: "homeoffice", zeit: "08:12",
          text: "Homeoffice ab 08:12?", nachricht: "Laptop im Heimnetz online.",
          antworten: [
            { antwort: "confirm", titel: "Bestätigen (08:12)", eingabe: null },
            { antwort: "minus_15", titel: "−15 min", eingabe: null },
            { antwort: "time", titel: "Andere Zeit …", eingabe: "8:05" },
            { antwort: "ignore", titel: "Ignorieren", eingabe: null },
          ],
        },
      ],
    },
  },
  "sensor.steuer_fahrten": { state: "152", attributes: { jahr: 2026, grenze: 180 } },
  "sensor.steuer_rest": { state: "28", attributes: { jahr: 2026 } },
  "sensor.steuer_ho": { state: "40", attributes: { jahr: 2026, hoechstens: 210 } },
  "sensor.steuer_buero": { state: "152", attributes: { jahr: 2026 } },
  "sensor.steuer_pauschale": { state: "240", attributes: { jahr: 2026 } },
  "sensor.steuer_003": {
    state: "1234.5", attributes: { jahr: 2026, hochrechnung_jahr: 5400 },
  },
};

const MAP = {
  current_session: "sensor.arbeitszeit_aktuelle_sitzung",
  work_active: "switch.arbeitszeit_arbeit_aktiv",
  work_today: "sensor.arbeitszeit_heute",
  target_reached: "sensor.arbeitszeit_soll_erreicht_um",
  saldo_week: "sensor.arbeitszeit_saldo_woche",
  forgotten: "binary_sensor.arbeitszeit_ausstempeln_vergessen",
  open_suggestions: "sensor.arbeitszeit_offene_vorschlage",
  "tax_current.company_car_trips": "sensor.steuer_fahrten",
  "tax_current.remaining_trips": "sensor.steuer_rest",
  "tax_current.home_office_days": "sensor.steuer_ho",
  "tax_current.office_days": "sensor.steuer_buero",
  "tax_current.home_office_allowance": "sensor.steuer_pauschale",
  "tax_current.flat_rate_value": "sensor.steuer_003",
  "tax_previous.office_days": null,
};

const DAY = {
  date: "2026-03-02", today: true, day_type: "office", manual_day_type: null,
  holiday: null, company_car_used: true, scheduled_workday: true, target_minutes: 480,
  net_minutes: 390, gross_minutes: 420, break_minutes: 30, deduction_minutes: 0,
  sessions: [
    { id: "s1", start: "2026-03-02T05:00:00+01:00", end: "2026-03-02T06:00:00+01:00",
      location: "homeoffice", open: false, source: "laptop", note: "früh" },
    { id: "open1", start: "2026-03-02T07:58:00+01:00", end: null, location: "office",
      open: true, source: "apple_home", note: null },
  ],
  breaks: [{ id: "b1", start: null, end: null, minutes: 15, source: "service", note: null }],
  open_session: { id: "open1", start: "2026-03-02T07:58:00+01:00", location: "office" },
};

async function setup(page, language) {
  await page.clock.setFixedTime(new Date("2026-03-02T10:30:00+01:00"));
  await page.setContent(PAGE);
  await page.evaluate(
    ({ states, map, day, language }) => {
      window.dayData = day;
      window.hass = {
        states,
        language,
        locale: { language, time_zone: "server" },
        config: { time_zone: "Europe/Berlin" },
        connection: {
          async subscribeMessage(callback) {
            window.mapListeners.push(callback);
            callback({ entry_id: "e1", language, entities: map });
            return () => {};
          },
        },
        async callWS(message) {
          window.calls.push(message);
          if (message.type === "arbeitszeit_steuer/day") return window.dayData;
          if (message.type === "call_service") {
            const error = window.serviceErrors[message.service];
            if (error) throw { code: "service_validation_error", message: error };
            if (message.service === "export") {
              return { response: { dateien: ["/config/arbeitszeit_steuer/export/sitzungen.csv"] } };
            }
            return { context: {}, response: message.return_response ? { eintraege: [] } : undefined };
          }
          throw new Error("unknown " + message.type);
        },
      };
      window.pushMap = (entities) =>
        window.mapListeners.forEach((cb) => cb({ entry_id: "e1", language, entities }));
      window.setHass = (changes) => {
        window.hass = { ...window.hass, ...changes };
        document.querySelectorAll("#cards > *").forEach((card) => (card.hass = window.hass));
      };
    },
    { states: STATES, map: MAP, day: DAY, language }
  );
  await page.addScriptTag({ path: MODULE, type: "module" });
  await page.waitForFunction(() => customElements.get("arbeitszeit-steuer-tax-card"));
  await page.evaluate(() => {
    const add = (tag, config) => {
      const card = document.createElement(tag);
      card.setConfig(config);
      card.hass = window.hass;
      card.id = tag.replace("arbeitszeit-steuer-", "");
      card.className = "slot";
      document.getElementById("cards").append(card);
    };
    add("arbeitszeit-steuer-status-card", {});
    add("arbeitszeit-steuer-suggestions-card", {});
    add("arbeitszeit-steuer-correction-card", {});
    add("arbeitszeit-steuer-tax-card", { year: "current" });
    add("arbeitszeit-steuer-entity-card", { card: { type: "tile", entity: "@work_today" } });
    add("arbeitszeit-steuer-entity-card", {
      card: { type: "tile", entity: "@tax_previous.office_days" },
    });
  });
  await page.waitForTimeout(100);
}

const text = (page, id) =>
  page.evaluate((id) => document.getElementById(id).shadowRoot.textContent.replace(/\s+/g, " "), id);
const click = (page, id, selector) =>
  page.evaluate(
    ({ id, selector }) => document.getElementById(id).shadowRoot.querySelector(selector).click(),
    { id, selector }
  );
const fill = (page, id, selector, value) =>
  page.evaluate(
    ({ id, selector, value }) => {
      const input = document.getElementById(id).shadowRoot.querySelector(selector);
      input.value = value;
      input.dispatchEvent(new Event("change"));
    },
    { id, selector, value }
  );
const lastCall = (page) => page.evaluate(() => window.calls[window.calls.length - 1]);
const settle = (page) => page.waitForTimeout(50);

async function testGerman(page) {
  await setup(page, "de");
  const consoleErrors = [];
  page.on("pageerror", (err) => consoleErrors.push(String(err)));

  // status
  let status = await text(page, "status-card");
  assert.match(status, /Büro seit 07:58/);
  assert.match(status, /6,5 h/);
  assert.match(status, /16:28/);
  assert.match(status, /−1,3 h|-1,3 h/);
  assert.match(status, /Ankunft 07:52/);
  await click(page, "status-card", "[data-stop]");
  await settle(page);
  assert.deepEqual(await lastCall(page), {
    type: "call_service", domain: "arbeitszeit_steuer", service: "stop", service_data: {},
  });
  await click(page, "status-card", "[data-start=homeoffice]");
  await settle(page);
  assert.deepEqual((await lastCall(page)).service_data, { ort: "homeoffice" });

  // suggestions
  assert.match(await text(page, "suggestions-card"), /Homeoffice ab 08:12\?/);
  await click(page, "suggestions-card", "button[data-answer=confirm]");
  await settle(page);
  let call = await lastCall(page);
  assert.equal(call.service, "respond_suggestion");
  assert.deepEqual(call.service_data, { vorschlag_id: "sug1", antwort: "confirm" });
  await click(page, "suggestions-card", "button[data-answer=time]");
  await fill(page, "suggestions-card", "[data-field=input]", "08:03");
  await click(page, "suggestions-card", "[data-send]");
  await settle(page);
  call = await lastCall(page);
  assert.deepEqual(call.service_data, { vorschlag_id: "sug1", antwort: "time", eingabe: "08:03" });

  // correction: rows, remove, discard, remove break, add
  const correction = await text(page, "correction-card");
  assert.match(correction, /05:00–06:00 Homeoffice/);
  assert.match(correction, /07:58–… \(läuft\) Büro/);
  assert.match(correction, /15 min Pause/);
  assert.match(correction, /Netto 6:30 h/);
  await click(page, "correction-card", "[data-remove=s1]");
  assert.match(await text(page, "correction-card"), /Sitzung 05:00–06:00 entfernen\?/);
  await fill(page, "correction-card", "[data-form] [name=begruendung]", "doppelt");
  await click(page, "correction-card", "[data-submit]");
  await settle(page);
  call = (await page.evaluate(() => window.calls.filter((c) => c.type === "call_service"))).pop();
  assert.equal(call.service, "correct_session");
  assert.deepEqual(call.service_data, { sitzung_id: "s1", loeschen: true, begruendung: "doppelt" });
  assert.match(await text(page, "correction-card"), /Gespeichert\./);

  await click(page, "correction-card", "[data-remove=open1]");
  assert.match(await text(page, "correction-card"), /Laufende Sitzung seit 07:58 verwerfen\?/);
  await click(page, "correction-card", "[data-submit]");
  await settle(page);
  call = (await page.evaluate(() => window.calls.filter((c) => c.type === "call_service"))).pop();
  assert.deepEqual(call.service_data, { sitzung_id: "open1", loeschen: true });

  await click(page, "correction-card", "[data-remove-break=b1]");
  await click(page, "correction-card", "[data-submit]");
  await settle(page);
  call = (await page.evaluate(() => window.calls.filter((c) => c.type === "call_service"))).pop();
  assert.equal(call.service, "add_pause");
  assert.deepEqual(call.service_data, { pause_id: "b1", loeschen: true });

  await click(page, "correction-card", "[data-edit=s1]");
  await fill(page, "correction-card", "[data-form] [name=start]", "04:45");
  await click(page, "correction-card", "[data-submit]");
  await settle(page);
  call = (await page.evaluate(() => window.calls.filter((c) => c.type === "call_service"))).pop();
  assert.deepEqual(call.service_data, { sitzung_id: "s1", datum: "2026-03-02", start: "04:45" });

  // a service error is shown in the card
  await page.evaluate(() => (window.serviceErrors.correct_session = "Überschneidung mit 08:00–12:00."));
  await click(page, "correction-card", "[data-add]");
  await fill(page, "correction-card", "[data-form] [name=start]", "08:00");
  await fill(page, "correction-card", "[data-form] [name=ende]", "09:00");
  await click(page, "correction-card", "[data-submit]");
  await settle(page);
  assert.match(await text(page, "correction-card"), /Überschneidung mit 08:00–12:00\./);
  call = (await page.evaluate(() => window.calls.filter((c) => c.type === "call_service"))).pop();
  assert.deepEqual(call.service_data, {
    datum: "2026-03-02", start: "08:00", ende: "09:00", ort: "office",
  });
  await page.evaluate(() => (window.serviceErrors = {}));
  await click(page, "correction-card", "[data-close]");

  // another day
  await click(page, "correction-card", "[data-shift='-1']");
  await settle(page);
  call = (await page.evaluate(() => window.calls.filter((c) => c.type.endsWith("/day")))).pop();
  assert.equal(call.datum, "2026-03-01");

  // tax: 152 of 180 is in the warning range
  const tax = await text(page, "tax-card");
  assert.match(tax, /Steuer 2026/);
  assert.match(tax, /152 \/ 180 Fahrten mit Dienstwagen/);
  assert.match(tax, /noch 28 bis 180/);
  assert.match(tax, /40 \/ 210/);
  assert.match(tax, /keine Steuerberatung/);
  const fill_color = await page.evaluate(
    () => document.getElementById("tax-card").shadowRoot.querySelector(".fill").style.background
  );
  assert.match(fill_color, /warning-color/);

  if (SCREENSHOTS) {
    await page.screenshot({ path: path.join(SCREENSHOTS, "cards-de.png"), fullPage: true });
  }

  // entity card: renamed entity id and a disabled entity
  const wrappers = await page.$$("arbeitszeit-steuer-entity-card");
  assert.equal(await wrappers[0].textContent(), "tile:sensor.arbeitszeit_heute");
  assert.equal(await wrappers[1].evaluate((el) => el.style.display), "none");
  await page.evaluate(() => {
    window.pushMap({ work_today: "sensor.my_work", "tax_previous.office_days": "sensor.alt" });
  });
  await settle(page);
  assert.equal(await wrappers[0].textContent(), "tile:sensor.my_work");
  assert.equal(await wrappers[1].textContent(), "tile:sensor.alt");

  assert.deepEqual(consoleErrors, []);
}

async function testEnglish(page) {
  await setup(page, "en");
  const status = await text(page, "status-card");
  assert.match(status, /Office since 07:58/);
  assert.match(status, /6\.5 h/);
  assert.match(status, /Done for today/);
  const suggestions = await text(page, "suggestions-card");
  assert.match(suggestions, /Confirm \(08:12\)/);
  assert.match(suggestions, /Other time/);
  assert.match(await text(page, "correction-card"), /05:00–06:00 Home office/);
  assert.match(await text(page, "tax-card"), /not tax advice/);
  if (SCREENSHOTS) {
    await page.screenshot({ path: path.join(SCREENSHOTS, "cards-en.png"), fullPage: true });
  }
}

async function testEmptySuggestions(page) {
  await setup(page, "de");
  await page.evaluate(() => {
    const states = { ...window.hass.states };
    states["sensor.arbeitszeit_offene_vorschlage"] = { state: "0", attributes: { vorschlaege: [] } };
    window.setHass({ states });
  });
  await settle(page);
  assert.equal(await page.evaluate(() => document.getElementById("suggestions-card").hidden), true);
}

(async () => {
  if (SCREENSHOTS) fs.mkdirSync(SCREENSHOTS, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  let failed = false;
  for (const test of [testGerman, testEnglish, testEmptySuggestions]) {
    try {
      await test(page);
      console.log(`ok   ${test.name}`);
    } catch (err) {
      failed = true;
      console.error(`FAIL ${test.name}\n${err.stack || err}`);
    }
  }
  await browser.close();
  process.exit(failed ? 1 : 0);
})();
