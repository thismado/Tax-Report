# Beispiel-Automationen

Die Integration stempelt und zählt. Was dein Zuhause dabei tun soll, legst du
mit eigenen Automationen fest. Die Beispiele zeigen beide Richtungen:

- **Arbeit → Zuhause**: Heizung, Zuhause-Modus, Licht und Urlaubsmodus folgen
  dem Arbeitsstatus.
- **Zuhause → Arbeit**: Ein Zuhause-Modus „Urlaub“ setzt den Tag auf Urlaub.

Die Beispiele kommen als YAML. Du kannst sie unter Einstellungen →
Automationen & Szenen → Neue Automation → ⋮ → „In YAML bearbeiten“ einfügen.
Ersetze die Entitäten deines Zuhauses (z. B. `climate.arbeitszimmer`) durch
deine eigenen.

## Inhalt

- [Welche Entität wofür](#welche-entität-wofür)
- [1. Arbeitszimmer heizen im Homeoffice](#1-arbeitszimmer-heizen-im-homeoffice)
- [2. Zuhause-Modus „Arbeiten“](#2-zuhause-modus-arbeiten)
- [3. Licht und „Nicht stören“](#3-licht-und-nicht-stören)
- [4. Urlaubsmodus aus dem Tagestyp](#4-urlaubsmodus-aus-dem-tagestyp)
- [5. Umgekehrt: Zuhause-Modus setzt den Tag](#5-umgekehrt-zuhause-modus-setzt-den-tag)
- [6. Bedingung, die Umbenennen übersteht](#6-bedingung-die-umbenennen-übersteht)

## Welche Entität wofür

Am einfachsten ist die Auswahl **Heute** (`select.arbeitszeit_heute`, englisch
`select.working_time_today`). Ihr Zustand fasst den Tag in einem Wert
zusammen:

| Zustand | Bedeutung |
| --- | --- |
| `homeoffice`, `office`, `business_trip` | Eingestempelt an diesem Ort |
| `off` | Nicht eingestempelt (noch nicht oder schon Feierabend) |
| `vacation`, `sick` | Urlaub bzw. krank (eingetragen oder aus dem Kalender) |
| `free` | Frei: eingetragen, Feiertag oder kein Arbeitstag |

Weitere nützliche Entitäten:

- `switch.arbeitszeit_arbeit_aktiv`: `on`, solange eine Sitzung läuft.
- `select.arbeitszeit_tagestyp_heute`: Tagestyp für die Steuer. Ein Tag mit
  Büro-Sitzung bleibt Bürotag, auch wenn du danach ausgestempelt hast. An
  Feiertagen ist er `holiday` (bis Version 0.8 `free`).
- `sensor.arbeitszeit_kurzstatus`: Das Attribut `modus` hat denselben Wert wie
  „Heute“.

Die IDs stammen von einer deutschen Installation. Hast du Entitäten
umbenannt, findest du die aktuelle ID unter Einstellungen → Geräte & Dienste
→ Arbeitszeit & Steuer → Gerät „Arbeitszeit“. Ohne feste ID kommt
[Beispiel 6](#6-bedingung-die-umbenennen-übersteht) aus.

## 1. Arbeitszimmer heizen im Homeoffice

Beim Einstempeln im Homeoffice wird das Arbeitszimmer auf 21 °C geheizt, nach
dem Ausstempeln oder einem Wechsel ins Büro auf 17 °C abgesenkt.

```yaml
alias: Arbeitszimmer im Homeoffice heizen
triggers:
  - trigger: state
    entity_id: select.arbeitszeit_heute
    to: homeoffice
    id: start
  - trigger: state
    entity_id: select.arbeitszeit_heute
    from: homeoffice
    not_to: [unavailable, unknown]
    id: ende
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.arbeitszimmer
    data:
      temperature: "{{ 21 if trigger.id == 'start' else 17 }}"
mode: queued
```

## 2. Zuhause-Modus „Arbeiten“

Home Assistant hat keinen eingebauten Zuhause-Modus. Meist ist das ein Helfer
„Auswahl“ (`input_select`), z. B. `input_select.zuhause_modus` mit den
Optionen „Normal“, „Arbeiten“ und „Urlaub“. Anlegen kannst du ihn unter
Einstellungen → Geräte & Dienste → Helfer.

Im Homeoffice springt der Modus auf „Arbeiten“, nach dem Ausstempeln zurück
auf „Normal“. Im Büro und auf Dienstreise bist du nicht zu Hause; dann ändert
die Automation nichts.

```yaml
alias: Zuhause-Modus folgt dem Homeoffice
triggers:
  - trigger: state
    entity_id: select.arbeitszeit_heute
    to: homeoffice
    id: arbeiten
  - trigger: state
    entity_id: select.arbeitszeit_heute
    from: homeoffice
    not_to: [unavailable, unknown]
    id: normal
conditions:
  # einen Urlaubsmodus nicht überschreiben
  - condition: not
    conditions:
      - condition: state
        entity_id: input_select.zuhause_modus
        state: Urlaub
actions:
  - action: input_select.select_option
    target:
      entity_id: input_select.zuhause_modus
    data:
      option: "{{ 'Arbeiten' if trigger.id == 'arbeiten' else 'Normal' }}"
mode: queued
```

Andere Automationen können dann auf den Zuhause-Modus reagieren, z. B. den
Staubsauger-Roboter nur fahren lassen, wenn der Modus nicht „Arbeiten“ ist.

## 3. Licht und „Nicht stören“

Beim Einstempeln im Homeoffice geht das Schreibtischlicht an, beim
Ausstempeln aus.

```yaml
alias: Schreibtischlicht im Homeoffice
triggers:
  - trigger: state
    entity_id: select.arbeitszeit_heute
    to: homeoffice
    id: an
  - trigger: state
    entity_id: select.arbeitszeit_heute
    from: homeoffice
    not_to: [unavailable, unknown]
    id: aus
actions:
  - action: "light.turn_{{ 'on' if trigger.id == 'an' else 'off' }}"
    target:
      entity_id: light.schreibtisch
mode: queued
```

**„Nicht stören“ auf dem Handy** lässt sich je nach System unterschiedlich
steuern. Diese Wege sind **nicht auf einem Gerät geprüft**:

- **Android:** Die Companion-App kennt Befehle per Benachrichtigung. Mit der
  Nachricht `command_dnd` und `command: priority_only` schaltet sie „Nicht
  stören“ ein, mit `command: off` wieder aus. Die App braucht dafür die
  Berechtigung „Zugriff auf Bitte nicht stören“.

  ```yaml
  - action: notify.mobile_app_mein_handy
    data:
      message: command_dnd
      data:
        command: priority_only
  ```

- **iPhone:** Home Assistant kann einen Fokus nicht direkt einschalten. Ein
  Weg ist eine persönliche Automation in der App Kurzbefehle, die z. B. bei
  einer bestimmten Benachrichtigung oder zu einer Uhrzeit einen Fokus setzt.
  Den Status kann sie per Aktion `arbeitszeit_steuer.status` abfragen (siehe
  [Companion-App](companion-app.md#siri-und-kurzbefehle)).

## 4. Urlaubsmodus aus dem Tagestyp

Steht der Tag auf Urlaub, z. B. aus deinem Urlaubskalender oder über „Heute“,
wird ein Helfer `input_boolean.urlaubsmodus` eingeschaltet. Er kann dann
Heizung, Alarmanlage oder Anwesenheitssimulation steuern. Am nächsten
Arbeitstag schaltet er sich wieder aus.

```yaml
alias: Urlaubsmodus aus dem Tagestyp
triggers:
  - trigger: state
    entity_id: select.arbeitszeit_heute
    not_from: [unavailable, unknown]
    not_to: [unavailable, unknown]
actions:
  - action: >-
      input_boolean.turn_{{ 'on' if trigger.to_state.state == 'vacation' else 'off' }}
    target:
      entity_id: input_boolean.urlaubsmodus
mode: queued
```

Die Automation reagiert nur auf Änderungen; ein Neustart von Home Assistant
schaltet nichts um. Ein Wochenende (`free`) zwischen
zwei Urlaubstagen schaltet den Urlaubsmodus aus; soll er über das Wochenende
bleiben, ändere die Bedingung z. B. auf
`trigger.to_state.state in ['vacation', 'free']`.

## 5. Umgekehrt: Zuhause-Modus setzt den Tag

Stellst du den Zuhause-Modus auf „Urlaub“, wird der heutige Tag als Urlaub
eingetragen. Eine laufende Sitzung endet dabei.

```yaml
alias: Zuhause-Modus Urlaub trägt Urlaub ein
triggers:
  - trigger: state
    entity_id: input_select.zuhause_modus
    to: Urlaub
conditions:
  - condition: state
    entity_id: binary_sensor.arbeitszeit_heute_arbeitstag
    state: "on"
actions:
  - action: select.select_option
    target:
      entity_id: select.arbeitszeit_heute
    data:
      option: vacation
```

Wichtig:

- Das trägt den Tag **direkt** ein, ohne Vorschlag zum Bestätigen. Korrigieren
  kannst du ihn jederzeit über „Heute“ oder die Korrektur-Karte.
- Es wirkt nur für **heute** und nur in dem Moment, in dem der Modus
  wechselt. Für mehrere Urlaubstage ist ein **Abwesenheitskalender** besser
  (Einstellungen der Integration → Feiertage & Abwesenheit). Er trägt jeden
  Tag ein, auch rückwirkend.
- Für einen bestimmten Tag gibt es die Aktion `arbeitszeit_steuer.set_tagestyp`
  mit `datum` und `typ: vacation`.

## 6. Bedingung, die Umbenennen übersteht

Statt einer festen Entitäts-ID kann eine Vorlage den Kurzstatus der
Integration suchen. Diese Bedingung ist wahr, solange du im Homeoffice
eingestempelt bist, egal wie die Entitäten heißen:

```yaml
conditions:
  - condition: template
    value_template: >-
      {% set s = integration_entities('arbeitszeit_steuer')
         | select('is_state_attr', 'kurzstatus', true) | first %}
      {{ state_attr(s, 'modus') == 'homeoffice' }}
```

Als Auslöser eignet sich dieselbe Vorlage mit `trigger: template`.
