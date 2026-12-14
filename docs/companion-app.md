# Arbeitszeit auf iPhone, Apple Watch, CarPlay & Co.

Mit der **Home Assistant Companion-App** kannst du ohne Dashboard stempeln und
die Arbeitszeit sehen: per Widget, im Kontrollzentrum, mit dem Action-Button,
auf der Apple Watch, in CarPlay und mit Siri. Die Integration liefert dafür
diese Bausteine:

- **Fünf Skripte** zum Stempeln und für den Status. Sie werden auf Wunsch mit
  einer Aktion angelegt und sind dann auf allen Geräten nutzbar.
- **Rückmeldung**: Nach jedem Stempeln per Skript kommt eine Bestätigung aufs
  Handy, z. B. „Büro ab 08:05 gestempelt“.
- **Sensor „Kurzstatus“** mit drei fertigen Textzeilen und einem
  Fortschrittswert für Widgets und Komplikationen.
- **Aktion `arbeitszeit_steuer.status`**: liefert den Status als Antwort,
  z. B. für Siri, und schickt ihn auf Wunsch als Benachrichtigung.

> **Hinweis zu den Menüpfaden**
> - Skripte, Sensor, Vorlagen und Aktionen sind in Home Assistant getestet.
> - Die Schritte in der Companion-App beschreiben die App für iOS und Android,
>   Stand Ende 2026. Sie wurden **nicht auf einem Gerät nachvollzogen** und
>   nicht mit der offiziellen Companion-Doku abgeglichen.
> - Menü- und Feldnamen können je nach App-Version und Sprache etwas
>   abweichen. Englische Namen stehen in Klammern.
> - Die offizielle Anleitung: [companion.home-assistant.io](https://companion.home-assistant.io/).

## Inhalt

- [Einmal einrichten](#einmal-einrichten)
- [Was geht wo](#was-geht-wo)
- [Vorlagen zum Kopieren](#vorlagen-zum-kopieren)
- [iPhone und iPad: Widgets](#iphone-und-ipad-widgets)
- [Sperrbildschirm](#sperrbildschirm)
- [Kontrollzentrum](#kontrollzentrum)
- [Action-Button](#action-button)
- [Apple Watch](#apple-watch)
- [CarPlay](#carplay)
- [Mac](#mac)
- [Siri und Kurzbefehle](#siri-und-kurzbefehle)
- [Android und Wear OS](#android-und-wear-os)
- [Werte des Kurzstatus](#werte-des-kurzstatus)
- [Fehlerbehebung](#fehlerbehebung)

## Einmal einrichten

### 1. Benachrichtigungsdienst prüfen

Die Rückmeldungen kommen über den Dienst der Companion-App, den du in der
Integration eingestellt hast (z. B. `notify.mobile_app_iphone`).

1. Dashboard **Arbeitszeit → Einstellungen** öffnen.
2. In der Kachel **Benachrichtigungen** auf **Test senden** tippen.
3. Kommt die Testnachricht an, ist alles bereit.

### 2. Skripte anlegen

1. **Entwicklerwerkzeuge → Aktionen** öffnen.
2. **Arbeitszeit & Steuer: Skripte für die Companion-App anlegen** wählen.
3. **Aktion ausführen** tippen.

Oder in YAML:

```yaml
action: arbeitszeit_steuer.create_scripts
```

Danach gibt es diese Skripte:

| Skript | Name | Wirkung |
| --- | --- | --- |
| `script.arbeitszeit_homeoffice` | Arbeitszeit: Homeoffice | Einstempeln im Homeoffice |
| `script.arbeitszeit_buero` | Arbeitszeit: Büro | Einstempeln im Büro |
| `script.arbeitszeit_dienstreise` | Arbeitszeit: Dienstreise | Einstempeln auf Dienstreise |
| `script.arbeitszeit_feierabend` | Arbeitszeit: Feierabend | Ausstempeln |
| `script.arbeitszeit_status` | Arbeitszeit: Status | Heutige Arbeitszeit als Benachrichtigung |

So verhalten sich die Skripte:

- Sie rufen nur Aktionen der Integration auf und enthalten keine Entity-IDs.
  Umbenannte Entitäten stören also nicht.
- Läuft beim Einstempeln eine Sitzung an einem anderen Ort, endet sie vorher.
- „Feierabend“ ohne laufende Sitzung meldet „Nicht eingestempelt“ statt
  eines Fehlers.
- Die Namen folgen der Systemsprache; auf Englisch heißen sie z. B.
  „Working time: Office“.

Beim Anlegen gilt:

- Die Skripte werden wie im Skript-Editor in `scripts.yaml` geschrieben.
- Skripte mit demselben Schlüssel bleiben **unverändert**. Ein erneuter
  Aufruf ergänzt nur fehlende Skripte; so lassen sich gelöschte wiederherstellen.
- Du kannst die Skripte danach frei bearbeiten (Einstellungen → Automationen &
  Szenen → Skripte), z. B. Symbol oder Namen ändern.

Fehlt in deiner `configuration.yaml` die Zeile `script: !include scripts.yaml`
(neue Installationen haben sie), stehen die Skripte danach zwar in
`scripts.yaml`, Home Assistant lädt sie aber nicht. Die Aktion meldet das.
Dann gibt es zwei Wege:

- Die Zeile in der `configuration.yaml` ergänzen und Home Assistant neu
  starten. Die Skripte sind danach da.
- Liegen deine Skripte woanders (z. B. `!include_dir_merge_named`), die Aktion
  mit **Nur Konfiguration** (`nur_konfiguration: true`) ausführen und die
  Skripte aus der Antwort dort einfügen. Die Einträge in `scripts.yaml` kannst
  du löschen.

### 3. In der App aktualisieren

Neue Skripte erscheinen in der Companion-App, sobald sie ihre Daten neu lädt.
Falls nicht: App ganz schließen und neu öffnen. Auf dem iPhone hilft auch
**Einstellungen → Companion App → Fehlerbehebung**.

## Was geht wo

| Gerät | Stempeln | Status sehen |
| --- | --- | --- |
| iPhone/iPad Home-Bildschirm | Widget „Skripte“ (Scripts) oder eigenes Widget | Widgets „Details“ und „Gauge“ |
| Sperrbildschirm | über das Kontrollzentrum | Widgets „Details“ und „Gauge“ |
| Kontrollzentrum (iOS 18+) | Steuerelement „Skript“ | Steuerelement „Seite öffnen“ |
| Action-Button (iPhone 15 Pro und neuer) | Steuerelement „Skript“ oder Kurzbefehl | Kurzbefehl |
| Apple Watch | Skripte in der Watch-App | Komplikation mit Vorlage |
| CarPlay | Skripte im Schnellzugriff | – |
| Mac | Widgets | Widgets |
| Siri | Kurzbefehl „Skript ausführen“ | Kurzbefehl „Vorlage rendern“ + „Text sprechen“ |
| Android | Widget „Button“ oder Schnelleinstellungs-Kachel | Widget „Vorlage“ |

## Vorlagen zum Kopieren

Widgets und Komplikationen zeigen Text aus **Vorlagen** (Templates). Jede
Vorlage unten sucht den Kurzstatus selbst. Das klappt auch, wenn du den Sensor
umbenennst oder Home Assistant auf Englisch läuft. Kopiere jeweils **die ganze
Zeile** in ein Feld.

| Feld | Vorlage |
| --- | --- |
| Zeile 1 („Büro seit 08:05“) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'zeile_1') }}` |
| Zeile 2 („Heute 3:55 von 8:00 h“) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'zeile_2') }}` |
| Zeile 3 („Soll erreicht um 16:35“) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'zeile_3') }}` |
| Alles in einem Satz (Siri) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'text') }}` |
| Kurz („Büro · 3:55“) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ states(s) }}` |
| Fortschritt 0…1 (Gauge) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'fortschritt') }}` |
| Heute („3:55“) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'heute') }}` |
| Soll erreicht um („16:35“) | `{% set s = integration_entities('arbeitszeit_steuer') \| select('is_state_attr', 'kurzstatus', true) \| first %}{{ state_attr(s, 'soll_erreicht_um') or '–' }}` |

In der Tabelle steht `\|` statt `|`, weil Markdown-Tabellen das so verlangen.
Beim Kopieren aus der gerenderten Seite ist es ein normaler senkrechter Strich.

Kürzer geht es mit der Entity-ID, solange du den Sensor nicht umbenennst:

```jinja
{{ state_attr('sensor.arbeitszeit_kurzstatus', 'zeile_1') }}
```

Auf einer englischen Installation heißt der Sensor
`sensor.working_time_short_status`.

**Testen:** Unter **Entwicklerwerkzeuge → Vorlage** siehst du sofort, was eine
Vorlage ergibt.

## iPhone und iPad: Widgets

### Stempeln mit dem Widget „Skripte“ (Scripts)

1. Home-Bildschirm lange drücken, oben links auf **+** (bzw. **Bearbeiten →
   Widget hinzufügen**) tippen.
2. **Home Assistant** suchen und das Widget **Skripte** (Scripts) wählen.
   Größe wählen und **Widget hinzufügen** tippen.
3. Das Widget lange drücken → **Widget bearbeiten** → die Skripte
   „Arbeitszeit: Homeoffice / Büro / Dienstreise / Feierabend“ auswählen.

Ein Tipp auf ein Skript stempelt; die Bestätigung kommt als Benachrichtigung.

### Eigenes Widget (Custom widgets)

Neuere Versionen der App bieten **eigene Widgets**. Darin lassen sich Skripte
und Zustände frei kombinieren, z. B. vier Stempel-Buttons in einem Widget.

1. Companion-App öffnen → **Einstellungen → Companion App → Widgets**.
2. Neues Widget anlegen und die vier Stempel-Skripte und das Status-Skript
   hinzufügen.
3. Auf dem Home-Bildschirm das Widget **Eigenes Widget** (Custom widget)
   hinzufügen und es lange drücken → **Widget bearbeiten** → dein Widget
   wählen.

### Status mit dem Widget „Details“

Das Widget zeigt bis zu drei Zeilen Text aus Vorlagen.

1. Widget **Details** von Home Assistant hinzufügen.
2. Lange drücken → **Widget bearbeiten**.
3. Die drei Textfelder füllen (oben, unten, Details; englisch etwa *Upper
   Text*, *Lower Text*, *Details Text*):
   - oben: Vorlage **Zeile 1**
   - unten: Vorlage **Zeile 2**
   - Details: Vorlage **Zeile 3**
4. Optional als Aktion beim Tippen **Skript ausführen → Arbeitszeit: Status**
   wählen, sonst öffnet ein Tipp die App.

### Fortschritt mit dem Widget „Gauge“

Das Widget zeigt einen Ring von 0 bis 1.

1. Widget **Gauge** von Home Assistant hinzufügen.
2. Lange drücken → **Widget bearbeiten**.
3. Felder füllen:
   - Wert (*Value*): Vorlage **Fortschritt 0…1**
   - Beschriftung des Werts (*Value Label*): Vorlage **Heute**
   - Min/Max-Beschriftung, falls vorhanden: z. B. `0` und `8 h`, oder leer
     lassen

**Aktualisierung:** iOS entscheidet selbst, wie oft Widgets neu laden
(meist alle paar Minuten bis Viertelstunden). Für den genauen Stand das Widget
antippen oder das Status-Skript nutzen.

## Sperrbildschirm

1. Sperrbildschirm lange drücken → **Anpassen → Sperrbildschirm**.
2. Ins Widget-Feld unter der Uhr tippen und **Home Assistant** wählen.
3. **Details** für Text (rechteckig) oder **Gauge** für den Ring (rund)
   hinzufügen. Danach die Vorlagen wie oben eintragen.

Zum Stempeln vom Sperrbildschirm aus eignet sich das
[Kontrollzentrum](#kontrollzentrum) bzw. ein Steuerelement unten am
Sperrbildschirm (iOS 18+).

## Kontrollzentrum

Ab **iOS 18** bietet die App Steuerelemente für das Kontrollzentrum.

1. Kontrollzentrum öffnen (von oben rechts nach unten wischen).
2. Oben links auf **+** tippen → **Steuerelement hinzufügen**.
3. **Home Assistant** suchen → **Skript** wählen.
4. Das neue Steuerelement antippen → **Arbeitszeit: Büro** (bzw. ein anderes
   Skript) auswählen.
5. Für weitere Orte und „Feierabend“ wiederholen.

Status als Seite: Steuerelement **Seite öffnen** (Open Page) mit dem Pfad
`/arbeitszeit-steuer/0` öffnet direkt das Dashboard.

Dieselben Steuerelemente kannst du ab iOS 18 auch **unten links und rechts am
Sperrbildschirm** statt Taschenlampe und Kamera ablegen (Sperrbildschirm
anpassen).

## Action-Button

Auf dem iPhone 15 Pro und neuer:

1. **Einstellungen → Action-Button** öffnen.
2. Zu **Steuerelemente** (Controls) blättern → **Steuerelement wählen** →
   **Home Assistant → Skript** → z. B. **Arbeitszeit: Büro**.

Ein Knopf für alles geht mit einem Kurzbefehl: Er fragt mit **Aus Menü
auswählen** nach Homeoffice, Büro, Dienstreise, Feierabend oder Status und
führt das passende Skript aus (siehe [Siri und Kurzbefehle](#siri-und-kurzbefehle)).
Im Action-Button dann **Kurzbefehl** wählen.

## Apple Watch

### Stempeln

1. Auf dem iPhone die Companion-App öffnen → **Einstellungen → Companion App
   → Apple Watch**.
2. Unter den Elementen der Watch **Element hinzufügen** → **Skript** →
   „Arbeitszeit: Homeoffice“, „… Büro“, „… Dienstreise“, „… Feierabend“ und
   „… Status“ hinzufügen. Reihenfolge per Ziehen anpassen.
3. Auf der Watch die Home-Assistant-App öffnen; die Skripte stehen als
   Buttons bereit. Ein Tipp stempelt, die Bestätigung kommt auf Handy und Watch.

Die Watch braucht dafür eine Verbindung zu Home Assistant, über das iPhone
oder über WLAN/Mobilfunk der Watch (siehe [Fehlerbehebung](#fehlerbehebung)).

### Komplikation

1. In der Companion-App → **Einstellungen → Companion App → Apple Watch →
   Komplikationen** (Complications) → **Hinzufügen**.
2. Eine **Familie** wählen:
   - mit Text (z. B. rechteckig/modular): Vorlagen **Zeile 1**, **Zeile 2**,
     **Zeile 3** in die Textzeilen;
   - rund mit Ring (Gauge): Vorlage **Fortschritt 0…1** als Wert und
     **Heute** als Text;
   - klein (nur Text): Vorlage **Kurz**.
3. Speichern. Auf der Watch das Zifferblatt lange drücken → **Bearbeiten** →
   Komplikationen → **Home Assistant** → die neue Komplikation wählen.

watchOS aktualisiert Komplikationen nur in Abständen. Die App kann sie
zusätzlich auffrischen; für den genauen Stand das Status-Skript nutzen.

## CarPlay

Die App zeigt in CarPlay einen **Schnellzugriff** (Quick Access).

1. Companion-App → **Einstellungen → Companion App → CarPlay**.
2. Im Schnellzugriff **Element hinzufügen** → **Skript** → „Arbeitszeit:
   Büro“, „… Dienstreise“ und „… Feierabend“.
3. Im Auto die Home-Assistant-App in CarPlay öffnen und tippen.

Ein Tipp stempelt sofort; die Bestätigung erscheint als Benachrichtigung.
Praktisch: „Büro“ beim Losfahren, „Feierabend“ beim Verlassen des Parkplatzes.
Die Dienstwagen-Erkennung der Integration arbeitet unabhängig davon weiter.

## Mac

Die Companion-App für macOS hat dieselben **Widgets** wie das iPhone
(Mitteilungszentrale bzw. Schreibtisch ab macOS 14). Einrichtung wie unter
[iPhone und iPad: Widgets](#iphone-und-ipad-widgets). Am Mac ist das Widget
„Details“ mit den drei Zeilen besonders nützlich.

## Siri und Kurzbefehle

Die Companion-App bringt Aktionen für die **Kurzbefehle**-App mit, u. a.
**Skript ausführen** (Run Script), **Vorlage rendern** (Render Template) und
**Aktion ausführen** (Perform Action). Jeder Kurzbefehl ist mit seinem Namen
per Siri aufrufbar.

### „Hey Siri, Büro“ – stempeln

1. App **Kurzbefehle** → **+**.
2. **Aktion hinzufügen** → **Home Assistant** → **Skript ausführen** →
   **Arbeitszeit: Büro**.
3. Den Kurzbefehl **Büro** nennen (bzw. „Ich bin im Büro“).

Für Homeoffice, Dienstreise und Feierabend genauso.

### „Hey Siri, wie lange heute?“ – Status vorlesen

1. App **Kurzbefehle** → **+**.
2. **Aktion hinzufügen** → **Home Assistant** → **Vorlage rendern** und die
   Vorlage **Alles in einem Satz** eintragen.
3. **Aktion hinzufügen** → **Text sprechen** (Speak Text) mit dem Ergebnis
   der vorigen Aktion.
4. Den Kurzbefehl **Wie lange heute** nennen.

Siri sagt dann z. B.: „Büro seit 08:05 · Heute 3:55 von 8:00 h · Soll erreicht
um 16:35“.

Ohne Vorlage geht es auch: **Skript ausführen → Arbeitszeit: Status** schickt
den Status als Benachrichtigung.

### Ein Kurzbefehl für alles

1. **Aus Menü auswählen** mit den Punkten Homeoffice, Büro, Dienstreise,
   Feierabend, Status.
2. Unter jedem Punkt **Skript ausführen** mit dem passenden Skript.
3. Den Kurzbefehl z. B. **Stempeln** nennen und auf den Action-Button oder den
   Home-Bildschirm legen.

### Status für Automationen und Kurzbefehle per Aktion

Die Aktion `arbeitszeit_steuer.status` gibt alle Werte des Kurzstatus zurück
und schickt sie auf Wunsch als Benachrichtigung:

```yaml
action: arbeitszeit_steuer.status
data:
  benachrichtigen: false   # Standard: true
response_variable: status
# status.text → "Büro seit 08:05 · Heute 3:55 von 8:00 h · Soll erreicht um 16:35"
```

Auch das Skript „Arbeitszeit: Status“ gibt diese Werte zurück, wenn es mit
Antwort aufgerufen wird.

## Android und Wear OS

Die Android-App hat eigene Widgets und Kacheln; die Bausteine sind dieselben.

- **Stempeln:** Home-Bildschirm lange drücken → **Widgets** → Home Assistant →
  **Button** (bzw. „Aktion“) → Aktion `script.turn_on` mit
  `script.arbeitszeit_buero` (oder direkt das Skript wählen). Für jeden Ort
  ein Widget.
- **Schnelleinstellungen:** App → **Einstellungen → Companion App →
  Kacheln verwalten** (Manage Tiles) → Kachel mit dem Skript belegen. Danach
  die Kachel in den Schnelleinstellungen hinzufügen.
- **Status:** Widget **Vorlage** (Template) mit der Vorlage **Zeile 1** bis
  **Zeile 3** (mehrzeilig in ein Feld:
  `… {{ state_attr(s, 'zeile_1') }}` Zeilenumbruch `{{ state_attr(s, 'zeile_2') }}`).
- **Wear OS:** Kacheln für Skripte und Komplikationen mit Vorlagen
  (Einstellungen der App auf der Uhr bzw. im Wear-OS-Bereich der Handy-App).

## Werte des Kurzstatus

Der Sensor **Kurzstatus** (`sensor.arbeitszeit_kurzstatus`) gehört zum Gerät
„Arbeitszeit“. Sein Zustand ist ein kurzer Text wie „Büro · 3:55“. Die Texte
folgen der Systemsprache (Deutsch oder Englisch).

| Attribut | Beispiel | Bedeutung |
| --- | --- | --- |
| `zeile_1` | Büro seit 08:05 | Ort und Start. Sonst „Feierabend 16:45“, „Nicht eingestempelt“, „Urlaub“, „Krank“, Name des Feiertags oder „Frei“ |
| `zeile_2` | Heute 3:55 von 8:00 h | Netto heute und Tagessoll (ohne Soll: „Heute 3:55 h“) |
| `zeile_3` | Soll erreicht um 16:35 | Danach „Soll erreicht ✓ 16:35“. „Ausstempeln vergessen?“ hat Vorrang. Ohne Soll: „Saldo Woche +1:15 h“ |
| `text` | Büro seit 08:05 · Heute … | Alle drei Zeilen in einem Satz |
| `fortschritt` | 0.49 | Netto / Soll, 0 bis 1 |
| `heute` / `heute_h` | 3:55 / 3.92 | Netto heute als Text bzw. in Stunden |
| `soll_h` | 8.0 | Tagessoll heute in Stunden (0 an freien Tagen) |
| `soll_erreicht_um` / `soll_erreicht` | 16:35 / false | Uhrzeit und ob sie schon erreicht ist |
| `eingestempelt`, `ort`, `ort_text`, `seit` | true, office, Büro, 08:05 | Laufende Sitzung |
| `saldo_woche` / `saldo_woche_h` | +1:15 / 1.25 | Saldo der Woche bis gestern |
| `tagestyp` | office | Tagestyp heute |
| `modus` | office | Wert der Auswahl „Heute“: Ort, `off`, `vacation`, `sick` oder `free` |
| `ausstempeln_vergessen` | false | Sitzung läuft zu lange |
| `kurzstatus` | true | Merkmal, an dem die Vorlagen den Sensor finden |

Automationen, die auf den Arbeitsstatus reagieren (Heizung, Licht,
Zuhause-Modus), stehen in [Beispiel-Automationen](automationen.md).

Die Zeilen ändern sich jede Minute. Sie werden deshalb **nicht im Verlauf
gespeichert**; nur der Zustand ist im Verlauf zu sehen.

## Fehlerbehebung

**Keine Bestätigung nach dem Stempeln.**
In den Einstellungen der Integration den Benachrichtigungsdienst prüfen
(„Test senden“). Gestempelt wird trotzdem. Das zeigt das Dashboard.

**Widget oder Komplikation zeigt nichts oder „None“.**
Vorlage unter Entwicklerwerkzeuge → Vorlage testen. Sie muss in einem Feld
**komplett** stehen, also mit dem `{% set s = … %}`-Teil am Anfang. Ist die
Integration deaktiviert oder nicht geladen, findet die Vorlage keinen Sensor.

**Skripte fehlen in der App.**
App schließen und neu öffnen. Auf dem iPhone unter **Einstellungen →
Companion App** die Daten neu laden lassen. Prüfen, ob die Skripte unter
Einstellungen → Automationen & Szenen → Skripte stehen.

**Unterwegs passiert nichts.**
Skripte, Widgets, Watch und CarPlay brauchen eine Verbindung zu Home
Assistant. Zu Hause genügt die interne Adresse. Unterwegs braucht die App eine
**externe Adresse** oder **Home Assistant Cloud** (Einstellungen → Companion
App → Server). Ohne das funktionieren diese Wege nur im Heimnetz. Die
Vorschläge der Integration kommen unterwegs ohnehin ohne Buttons (siehe
README, Benachrichtigungen).

**„Feierabend“ meldet „Nicht eingestempelt“.**
Es lief keine Sitzung, z. B. weil schon per Zone oder Apple Home
ausgestempelt wurde. Das Dashboard zeigt die Sitzungen des Tages.

**Das Widget ist nicht auf dem neuesten Stand.**
iOS und watchOS laden Widgets und Komplikationen selbst nach, nicht jede
Minute. Antippen öffnet die App mit dem aktuellen Stand; das Status-Skript
schickt ihn als Benachrichtigung.

**Skripte geändert und kaputt gemacht?**
Das Skript in Home Assistant löschen und `arbeitszeit_steuer.create_scripts`
erneut ausführen. Fehlende Skripte werden neu angelegt, die übrigen bleiben.
