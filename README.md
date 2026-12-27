<img src="custom_components/arbeitszeit_steuer/brand/icon.png" alt="" width="96" align="right">

# Tax-Report – Arbeitszeit & Steuer für Home Assistant

[![Validate](https://github.com/thismado/Tax-Report/actions/workflows/validate.yml/badge.svg)](https://github.com/thismado/Tax-Report/actions/workflows/validate.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories/)

Eine Custom Integration, die Arbeitszeit erfasst, den Arbeitsort erkennt
(Homeoffice, Büro, Dienstreise) und daraus eine Steuerübersicht
erstellt. Dazu gehören Homeoffice-Pauschale, Entfernungspauschale und der
Vergleich 0,03 % gegenüber 0,002 % beim Dienstwagen. Sie ersetzt einen
iOS-Kurzbefehl, eine Numbers-Tabelle und ein YAML-Paket.

> **Wichtig**
> - Die Auswertung ist eine **Hilfe für die Steuererklärung und keine Steuerberatung**.
>   Prüfe die Werte vor der Abgabe.
> - Die Integration ist **kein Fahrtenbuch**. Sie zählt nur Bürotage, an denen
>   der Dienstwagen genutzt wurde. Ein ordnungsgemäßes Fahrtenbuch braucht mehr.
> - Alle Daten bleiben lokal in Home Assistant.

## Inhalt

- [Funktionen](#funktionen)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Entitäten](#entitäten)
- [Erkennung und Vorschläge](#erkennung-und-vorschläge)
- [Benachrichtigungen](#benachrichtigungen)
- [Apple Home](#apple-home)
- [Companion-App: Widgets, Watch, CarPlay, Siri](#companion-app-widgets-watch-carplay-siri)
- [Dashboard](#dashboard)
- [Arbeitszeit, Pausen und Saldo](#arbeitszeit-pausen-und-saldo)
- [Tagestyp, Feiertage und Abwesenheit](#tagestyp-feiertage-und-abwesenheit)
- [Beispiel-Automationen](docs/automationen.md)
- [Steuer](#steuer)
- [Dienstreisen und Verpflegung](#dienstreisen-und-verpflegung)
- [Reparaturen „Tag prüfen“](#reparaturen-tag-prüfen)
- [Services](#services)
- [Export und Import](#export-und-import)
- [Datenhaltung](#datenhaltung)
- [Fehlerbehebung](#fehlerbehebung)
- [Entwicklung](#entwicklung)
- [Skizzen](docs/skizzen/README.md)

## Funktionen

- **Stempeln** per Dashboard, Schalter, Apple Home, Service oder
  Benachrichtigung. Die Auswahl **„Heute“** fasst alles in einem Wert:
  Homeoffice, Büro, Dienstreise, nicht eingestempelt, Urlaub, Krank oder Frei. Mehrere Sitzungen je Tag; Sitzungen über Mitternacht
  werden am Tageswechsel geteilt.
- **Erkennung** von Homeoffice (Laptop im Heimnetz), Büro (Zone) und
  Dienstreise (Kalender-Stichwort oder Entfernung). Erkennung stempelt nicht
  heimlich: Sie schickt einen **Vorschlag**, den du bestätigst, verschiebst oder
  ignorierst.
- **Ortswechsel**: Die laufende Sitzung endet beim letzten Ereignis am alten
  Ort (z. B. Laptop offline). Die Lücke bis zum neuen Ort zählt als Pause.
- **Pausenabzug** nach Arbeitszeitgesetz (über 6 h: 30 min, über 9 h: 45 min).
  Erfasste Pausen werden auf die volle Pause aufgerundet.
- **Tagessoll** (Standard 8 h), „Soll erreicht um“ und **Gleitzeitsaldo** für
  Woche, Monat und Jahr.
- **Arbeitstage** aus Wochentagen, dem Kalender der Integration „Feiertag“,
  festen freien Tagen wie Heiligabend und Silvester,
  Abwesenheitskalendern (Urlaub, Krank, Frei) und optional einem
  Workday-Sensor. **Feiertage** verringern den Saldo nicht, auch wenn sie erst
  nachträglich erkannt werden.
- **Dienstwagen**: Ankunft und Abfahrt am Büro (Tracker des Fahrzeugs),
  Kilometerstand, Rad-Tage per Klick ausnehmen.
- **Steuer** für das laufende Jahr und das Vorjahr als feste Sensoren.
- **Dienstreisen** ein- und mehrtägig mit **Verpflegungspauschalen**
  (14 €/28 €), Kürzung für gestellte Mahlzeiten und Erstattung durch den
  Arbeitgeber. Abfahrt und Rückkehr werden über die Home-Zone erfasst.
- **Dreimonatsfrist** je Ort: Der Ort kommt aus der Adresse des Dienstwagens
  oder von Hand. Etwa zwei Wochen vor Ablauf kommt eine Warnung, danach
  entfällt die Pauschale automatisch.
- **Reparaturen „Tag prüfen“**: Tage mit unbeantworteten Vorschlägen oder
  mehr als 10 Stunden erscheinen unter Einstellungen → System → Reparaturen, mit
  „Stimmt so“ oder „Zeiten korrigieren“.
- **Tagesabschluss** um 23:55 Uhr mit Protokolleintrag. Spätere Korrekturen
  schließen den Tag neu ab (Revisionen).
- **Dashboard mit eigenen Karten**, beim Einrichten automatisch angelegt:
  Status mit Stempel-Buttons, Vorschläge beantworten, Sitzungen und Pausen
  jedes Tages bearbeiten, nachtragen, entfernen oder eine laufende Sitzung
  verwerfen, Steuer mit 180-Fahrten-Anzeige. Umbenannte Entitäten stören
  nicht.
- **Einstellungen** als eigene Seite im Dashboard: alle Werte auf einen Blick,
  direkt änderbar. Die wichtigsten (Tagessoll, Arbeitstage, Pausenabzug,
  „Vergessen?“, Abendfrage) gibt es auch als Entitäten, z. B. für
  Automationen; sie wirken sofort, ohne Neuladen der Integration.
- **Companion-App**: Auf Wunsch legt die Integration Skripte zum Stempeln an,
  für Widgets, Kontrollzentrum, Action-Button, Apple Watch, CarPlay und Siri.
  Jeder Stempel wird bestätigt. Der Sensor „Kurzstatus“ liefert fertige
  Textzeilen für Widgets und Komplikationen.
- **Automationen**: Heizung, Licht oder ein Zuhause-Modus können dem
  Arbeitsstatus folgen; [Beispiele zum Kopieren](docs/automationen.md).
- **Export** als CSV (Numbers/Excel) und **Import** von Arbeitszeiten aus
  **Excel-Dateien** mit Vorschau und Rückgängig, dazu die CSV-Dateien des
  alten YAML-Pakets.
- Append-only-Journal: Korrekturen überschreiben nichts, das Original bleibt
  nachvollziehbar.

## Voraussetzungen

| Was | Wofür | Pflicht |
| --- | --- | --- |
| Home Assistant **2026.10** oder neuer | | ja |
| Eine **Person** und eine **Zone für das Büro** | Büro-Erkennung, Anwesenheit | ja |
| **Companion-App** (iOS) mit `notify.mobile_app_…` | Vorschläge mit Buttons | empfohlen |
| Integration **„Feiertag“** (Holiday) | Feiertage als Kalender | empfohlen |
| `device_tracker` oder `binary_sensor` des **Firmenlaptops** | Homeoffice-Erkennung | optional |
| Tracker und Kilometerstand des **Dienstwagens** (z. B. Skoda-Integration) | Ankunft am Büro, Kilometer | optional |
| Sensor mit der **Adresse** des geparkten Dienstwagens | Ort der Dienstreisen für die Dreimonatsfrist | optional |
| Kalender mit Urlaub/Krank, Kalender mit Dienstreisen | Tagestyp, Dienstreise | optional |
| **HomeKit Bridge** | Stempeln aus Apple Home | optional |

## Installation

### HACS (benutzerdefiniertes Repository)

1. HACS öffnen → ⋮ → **Benutzerdefinierte Repositories**.
2. Repository `https://github.com/thismado/Tax-Report`, Typ **Integration**,
   hinzufügen.
3. „Arbeitszeit & Steuer“ suchen, herunterladen, Home Assistant neu starten.

Oder direkt per Link:
[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=thismado&repository=Tax-Report&category=integration)

HACS installiert das neueste Release oder, solange es keines gibt, den Stand
von `main`.

### Manuell

Das [Repository](https://github.com/thismado/Tax-Report) herunterladen und den
Ordner `custom_components/arbeitszeit_steuer` nach
`/config/custom_components/` kopieren und Home Assistant neu starten.

## Einrichtung

**Einstellungen → Geräte & Dienste → Integration hinzufügen → „Arbeitszeit &
Steuer“.** Der Assistent hat drei Schritte:

1. **Person & Arbeitsorte**: Person, Büro-Zone, Entfernung Wohnung – erste
   Tätigkeitsstätte (volle Kilometer, kürzeste Straßenverbindung).
2. **Benachrichtigungen**: Notify-Dienst der Companion-App, Uhrzeit für
   „Vergessen?“, Stunden bis eine Sitzung als vergessen gilt, Erinnerung an
   unbeantwortete Vorschläge, Abendfrage.
3. **Arbeitstag & Abwesenheit**: Arbeitstage, Feiertagskalender, feste freie
   Tage („Jedes Jahr frei“), Abwesenheitskalender mit Stichworten, optional
   Workday-Sensor.

Nach dem letzten Schritt legt die Integration das [Dashboard](#dashboard)
„Arbeitszeit“ an.

Alles Weitere stellst du am bequemsten im Dashboard auf der Seite
**[Einstellungen](#einstellungen-im-dashboard)** ein. Dieselben Einstellungen
stehen auch unter **Konfigurieren** (Optionen), etwa wenn du das Dashboard
gelöscht hast. Das Menü hat fünf Punkte; jede Seite ist in aufklappbare
Abschnitte geteilt:

| Menüpunkt | Abschnitte |
| --- | --- |
| Allgemein | **Person & Arbeitsweg** (Person, Entfernung) · **Benachrichtigungen** (Dienst der Companion-App, „Vergessen?“, Erinnerung, Abendfrage) · **Dashboard** (Ziel der Links) |
| Arbeitszeit & Arbeitstage | **Tagessoll & Pausen** (zeigt die Anwesenheit inkl. Pause) · **Arbeitstage** (Wochentage, Workday-Sensor) · **Feiertage & Abwesenheit** (Kalender, „Jedes Jahr frei“, Stichworte) |
| Erkennung | **Homeoffice – Laptop** (mit Live-Prüfung) · **Büro – Zone** · **Dienstreise** (Kalender, Stichwort, Entfernungsregel) |
| Dienstwagen & Steuer | **Dienstwagen** (Position, Kilometerstand, Adress-Sensor, Listenpreis, E-Auto-Faktor) · **Dienstreisen und Verpflegung** (Erstattung durch den Arbeitgeber, Frühstück bei Übernachtung) · **Steuerparameter anpassen**: Jahr wählen, danach folgt die Seite mit den Sätzen inkl. Verpflegungspauschalen |
| Aktionen je Ort | je Ort ein Abschnitt: Lichter, Schalter, Szenen, Skripte bei Start und Ende |

Nichts wird anhand von Entity-IDs geraten: Was nicht ausgewählt ist, wird
nicht genutzt.

## Entitäten

Die Integration legt drei Geräte an. Die IDs gelten für eine deutsche
Installation; bei Englisch heißen sie z. B. `sensor.working_time_today`. Du
kannst Entitäten umbenennen und Bereichen zuordnen: Das Dashboard findet sie
trotzdem (siehe [Dashboard](#dashboard)).

**Gerät „Arbeitszeit“**

| Entität | Bedeutung |
| --- | --- |
| `switch.arbeitszeit_arbeit_aktiv` | Ein = eingestempelt (am gewählten Ort), Aus = ausstempeln |
| `select.arbeitszeit_heute` | Eine Wahl für heute: Ort startet oder wechselt die Sitzung, „Nicht eingestempelt“ stempelt aus, Urlaub/Krank/Frei stempelt aus und trägt den Tag ein. Zeigt den aktuellen Stand |
| `select.arbeitszeit_arbeitsort` | Ort der laufenden bzw. nächsten Sitzung; Wechsel startet eine neue Sitzung |
| `select.arbeitszeit_tagestyp_heute` | Automatisch, Homeoffice, Büro, Dienstreise, Urlaub, Krank, Feiertag, Frei |
| `switch.arbeitszeit_stempel_homeoffice` / `_buro` / `_dienstreise` | Für Apple Home: Ein = Start, Aus = Ende, mit Rückmeldung |
| `sensor.arbeitszeit_heute` | Netto heute (h). Attribute: Sitzungen mit IDs, Brutto, Pausen, Dienstwagen-Ankunft/-Abfahrt |
| `sensor.arbeitszeit_woche` / `_monat` / `_jahr` | Netto des Zeitraums (h) |
| `sensor.arbeitszeit_saldo_woche` / `_monat` / `_jahr` | Gleitzeitsaldo bis gestern (h) |
| `sensor.arbeitszeit_aktuelle_sitzung` | Start der laufenden Sitzung |
| `sensor.arbeitszeit_soll_erreicht_um` | Uhrzeit, zu der das Tagessoll inkl. Pause erreicht ist |
| `sensor.arbeitszeit_offene_vorschlage` | Anzahl offener Vorschläge; Attribut `vorschlaege` |
| `sensor.arbeitszeit_kurzstatus` | Kurzer Text wie „Büro · 3:55“; Attribute mit drei Zeilen und Fortschritt für Widgets (siehe [Companion-App](docs/companion-app.md#werte-des-kurzstatus)) |
| `binary_sensor.arbeitszeit_heute_arbeitstag` | Heute Arbeitstag; Attribute Grund, Feiertag, Abwesenheit |
| `binary_sensor.arbeitszeit_ausstempeln_vergessen` | Sitzung läuft zu lange |

Dazu kommen Einstellungen als Entitäten (Kategorie „Konfiguration“). Sie
speichern in dieselben Optionen wie der Dialog und wirken sofort:

| Entität | Einstellung |
| --- | --- |
| `number.arbeitszeit_tagessoll` | Soll je Arbeitstag (h) |
| `switch.arbeitszeit_arbeitstag_montag` … `_sonntag` | Arbeitstage; der letzte lässt sich nicht abschalten |
| `switch.arbeitszeit_automatischer_pausenabzug` | Pausenabzug nach Arbeitszeitgesetz |
| `time.arbeitszeit_vergessen_um` | Uhrzeit für „Vergessen?“ |
| `switch.arbeitszeit_abendfrage` / `time.arbeitszeit_abendfrage_um` | Abendfrage „… stimmt das?“ und ihre Uhrzeit |

**Geräte „Steuer laufendes Jahr“ und „Steuer Vorjahr“** (je 14 Sensoren,
`sensor.steuer_laufendes_jahr_…` bzw. `sensor.steuer_vorjahr_…`):
Homeoffice-Tage, Bürotage, Bürotage mit Dienstwagen, Dienstreisetage,
Dienstreisen, Verpflegungspauschalen, Urlaubstage, Krankheitstage,
Homeoffice-Pauschale, Entfernungspauschale, geldwerter Vorteil 0,03 % und
0,002 %, Differenz zugunsten Einzelbewertung, verbleibende Fahrten bis 180.

| Sensor | Bedeutung |
| --- | --- |
| `…_dienstreisen` | Anzahl der Reisen; Attribute `eintaegig`, `mehrtaegig`, `tage_teilpauschale` (14 €), `tage_vollpauschale` (28 €), `tage_dreimonatsfrist_abgelaufen`, `laufende_reise_seit`; im laufenden Jahr auch `dreimonatsfristen` (laufende Fristen mit `ort`, `beginn`, `ende`, `abgelaufen`, `letzter_tag_vor_ort`, `neubeginn_ab`) |
| `…_urlaubstage` | Nur geplante Arbeitstage: Wochenenden und [Feiertage](#feiertage) im Urlaub zählen nicht, auch wenn sie im Kalender oder von Hand als Urlaub eingetragen sind. Es zählen ganze Tage |
| `…_krankheitstage` | Alle als krank eingetragenen Kalendertage, auch am Wochenende |
| `…_verpflegungspauschalen` | Pauschalen nach Kürzung für Mahlzeiten (€); Attribute `pauschalen`, `kuerzungen`, `erstattet`, `absetzbar`, `laufende_reise_seit` |

## Erkennung und Vorschläge

Ein Vorschlag erscheint nur an einem **Arbeitstag**, also nicht am
Wochenende, an Feiertagen, im Urlaub oder bei Krankheit.

### Homeoffice: Laptop im Heimnetz

- Laptop **online** (Standard: 2 min stabil) und du bist zu Hause →
  „Homeoffice ab 08:12?“.
- Laptop **offline** (Standard: 10 min stabil) während einer
  Homeoffice-Sitzung → „Pause oder Feierabend?“ mit der Offline-Zeit als Ende.
  - **Pause**: Die Sitzung endet. Kommt der Laptop zurück, fragt Home
    Assistant wieder.
  - **Feierabend**: Die Sitzung endet. Dieser Melder schlägt heute keinen
    Start mehr vor.

**Firmenlaptops sind schwer zu erkennen.** Bitte vor dem Einrichten prüfen:

- Viele Firmenlaptops **antworten nicht auf Ping** (Firewall). Ein
  Ping-`binary_sensor` bleibt dann dauerhaft „aus“.
- WLAN mit **privater/zufälliger MAC-Adresse** ändert die Adresse je Netz oder
  regelmäßig. Ein Router-Tracker (z. B. FRITZ!Box, UniFi) erkennt das Gerät
  dann als neu. Abhilfe: im WLAN-Profil des Heimnetzes die feste
  Hardware-Adresse erlauben (falls die IT das zulässt), LAN-Kabel oder
  Dockingstation mit fester MAC nutzen.
- **Standby** und **VPN** können „offline“ melden, obwohl du arbeitest. Die
  Offline-Verzögerung fängt kurze Aussetzer ab.
- Die Live-Prüfung im Optionsdialog zeigt den aktuellen Zustand der
  gewählten Entität. Klapp den Laptop auf und zu und beobachte, ob sie
  zuverlässig wechselt.

### Büro: Zone

- Betreten der Büro-Zone → „Büro ab 07:58?“. Läuft noch eine
  Homeoffice-Sitzung, heißt der Vorschlag „Wechsel zu Büro ab …?“. Die alte
  Sitzung endet beim letzten Ereignis dort (z. B. Laptop offline um 07:20),
  die Fahrzeit zählt als Pause.
- Verlassen der Büro-Zone → „Feierabend um 16:45?“, auch mit dem Button
  „Pause“ (z. B. Mittag außer Haus).

### Dienstreise

- **Kalender-Stichwort** (Standard „Dienstreise“): Hat der Tag einen solchen
  Termin und du verlässt die Home-Zone, wird **direkt gestempelt**. Du bekommst
  eine Info mit dem Termin. Bei der Rückkehr kommt „Dienstreise beendet um
  …?“.
- **Entfernungsregel** (optional): Entfernst du dich an einem Arbeitstag
  weiter als eingestellt (Standard 30 km) von zu Hause, wird ab dem Verlassen
  der Home-Zone eine Dienstreise gestempelt. Auch hier kommt eine Info. Die
  Position kommt von der Person oder vom Dienstwagen.
- Die **Reise** für die Verpflegungspauschalen läuft unabhängig von den
  Sitzungen vom Verlassen der Wohnung bis zur Rückkehr, siehe
  [Dienstreisen und Verpflegung](#dienstreisen-und-verpflegung).

### Dienstwagen

Fährt der Wagen in die Büro-Zone oder heraus, speichert die Integration
**Ankunft** und **Abfahrt** mit Kilometerstand. Das zeigt sie im Dashboard
und in Rückmeldungen und nutzt es für die 0,002-%-Zählung.

Ob der Dienstwagen an einem Bürotag genutzt wurde, wird so entschieden:

1. Manuelle Angabe (`set_tagestyp` mit `dienstwagen_genutzt`, Button „Ohne
   Dienstwagen (Rad)“).
2. Ankunft des Wagens am Büro.
3. Kilometerstand des Tages mindestens so groß wie die Entfernung.
4. Sonst: ja.

### Vergessen und Abendfrage

- Läuft eine Sitzung länger als eingestellt (Standard 10 h) oder bist du zur
  „Vergessen?“-Uhrzeit (Standard 20:00) noch eingestempelt, kommt „Noch
  eingestempelt seit 07:10“. Die Buttons sind „Feierabend um …“ (letztes
  erkanntes Ereignis, z. B. Laptop offline), „Andere Zeit …“, „Jetzt beenden“
  und „Ignorieren“. Liegt schon ein Stopp-Vorschlag für die Sitzung vor,
  entfällt diese Frage.
- Die **Abendfrage** (Standard 21:00) fasst den Tag zusammen: „Heute: Büro,
  7,8 h – stimmt das?“ mit den Sitzungen. Die Buttons sind „Stimmt“, „Zeiten
  korrigieren …“ und an Bürotagen mit Dienstwagen „Ohne Dienstwagen (Rad)“.

## Benachrichtigungen

Vorschläge kommen als Benachrichtigung der Companion-App. Die Buttons sind:

| Button | Wirkung |
| --- | --- |
| Bestätigen (08:12) | Stempelt mit der vorgeschlagenen Zeit |
| −5 min / +5 min | Verschiebt die Zeit; die Benachrichtigung wird aktualisiert |
| Andere Zeit … | Freitext: `8:05`, `08.05`, `0805`, `805`, `8` (optional „Uhr“) |
| Anderer Ort | Gleiche Zeit, anderer Arbeitsort |
| Pause / Feierabend | Bei Stopp-Vorschlägen (Laptop: beide, Büro-Zone: Pause) |
| Stimmt | Abendfrage: Tag bestätigt |
| Zeiten korrigieren … | Abendfrage: `8:00-12:00, 12:30-16:45` ersetzt die Sitzungen des Tages |
| Ohne Dienstwagen (Rad) | Abendfrage an Bürotagen: zählt nicht für die 180 Fahrten |
| Ignorieren | Verwirft den Vorschlag. Bei Start-Vorschlägen schlägt dieser Melder heute keinen Start mehr vor |

- **Buttons nur zu Hause**: Ein Button-Druck muss Home Assistant erreichen.
  Ist Home Assistant nur im Heimnetz erreichbar, scheitern Antworten von
  unterwegs. Deshalb kommen Vorschläge unterwegs **ohne Buttons**, mit dem
  Hinweis „zu Hause kommt die Frage mit Buttons erneut“. Beim Heimkommen
  werden offene Vorschläge mit Buttons erneut geschickt. Unterwegs kannst du
  im Dashboard antworten, falls es erreichbar ist.
- **Ungültige Eingaben** (z. B. `8:75`) führen zu einer neuen Benachrichtigung
  mit Fehlerhinweis. Der Vorschlag bleibt erhalten.
- **Erinnerung**: Unbeantwortete Vorschläge kommen nach 30 min einmal wieder
  (einstellbar, 0 = aus).
- **Unbestätigt**: Was um Mitternacht noch offen ist, verfällt und wird im
  Tagesabschluss als „unbestätigte Vorschläge“ gezählt.
- Jede Benachrichtigung verlinkt auf das Dashboard (Optionen → Allgemein →
  Dashboard, Standard `/arbeitszeit-steuer/0`).
- Dieselben Antworten gibt es in der **Vorschläge-Karte** im Dashboard.

## Apple Home

Die drei Schalter **„Stempel Homeoffice / Büro / Dienstreise“** sind für
Apple Home gedacht. Einschalten stempelt **direkt** ein, Ausschalten stempelt
aus. Danach kommt eine **Rückmeldung** per Benachrichtigung mit Link zum
Dashboard. Beim Büro steht dort auch die **Ankunfts- bzw. Abfahrtszeit des
Dienstwagens**. So siehst du gleich, ob du die Zeit nachträglich anpassen
solltest.

Einrichtung:

1. **HomeKit Bridge** einrichten (Einstellungen → Geräte & Dienste → HomeKit
   Bridge) und die drei Schalter `switch.arbeitszeit_stempel_…` freigeben.
   Am besten eine eigene Bridge im Modus „Bridge“ nur mit diesen Schaltern.
2. In der Home-App unter **Automation** eine Automation anlegen, z. B. „Wenn
   ich am Büro ankomme → Stempel Büro einschalten“ und „Wenn ich das Büro
   verlasse → Stempel Büro ausschalten“.
3. Ortsbasierte Automationen brauchen eine **Steuerzentrale** (HomePod oder
   Apple TV).

Apple Home und die Zonen-Erkennung können parallel laufen. Startet Apple Home
die Sitzung, wird der passende offene Vorschlag hinfällig.

## Companion-App: Widgets, Watch, CarPlay, Siri

Ohne Dashboard stempeln und die Arbeitszeit sehen, mit der Companion-App:

1. **Skripte anlegen** (einmal, nur auf Wunsch): Entwicklerwerkzeuge →
   Aktionen → **Arbeitszeit & Steuer: Skripte für die Companion-App anlegen**.
   Das legt fünf Skripte an: „Arbeitszeit: Homeoffice“, „… Büro“,
   „… Dienstreise“, „… Feierabend“ und „… Status“. Vorhandene Skripte bleiben
   unverändert.
2. **Skripte auf die Geräte legen**: als Widget, im Kontrollzentrum, auf dem
   Action-Button, auf der Apple Watch, in CarPlay oder als Siri-Kurzbefehl.
   Jedes Stempeln wird per Benachrichtigung bestätigt („Büro ab 08:05
   gestempelt“).
3. **Status anzeigen**: Der Sensor „Kurzstatus“ hat drei fertige Zeilen
   („Büro seit 08:05“, „Heute 3:55 von 8:00 h“, „Soll erreicht um 16:35“) und
   einen Fortschritt von 0 bis 1. Damit lassen sich Widgets, Komplikationen
   und Siri füttern.

Die Schritte je Gerät und alle Vorlagen zum Kopieren stehen in
**[docs/companion-app.md](docs/companion-app.md)**.

## Dashboard

![Dashboard-Skizze](docs/skizzen/05-dashboard.png)

*Skizze aus der Planung; das angelegte Dashboard ist in die Ansichten Heute, Saldo, Steuer und Einstellungen aufgeteilt.*

Beim ersten Einrichten legt die Integration das Dashboard **„Arbeitszeit“**
an (Seitenleiste, Adresse `/arbeitszeit-steuer`). Danach gehört es dir: Du
kannst es unter Einstellungen → Dashboards umbenennen, bearbeiten oder
löschen. Die Integration legt es nicht noch einmal von selbst an. Neu anlegen
geht mit der Aktion `arbeitszeit_steuer.create_dashboard`.

- **Heute**: Status, offene Vorschläge, Korrigieren, Schalter (Ort, Tagestyp,
  Apple-Home-Stempel).
- **Saldo**: Woche, Monat, Jahr und Verlauf je Tag und Woche.
- **Steuer**: laufendes Jahr und Vorjahr.
- **Einstellungen**: alle Einstellungen der Integration (siehe unten).

### Einstellungen im Dashboard

Die Seite **Einstellungen** (`/arbeitszeit-steuer/einstellungen`) zeigt oben
die häufigsten Einstellungen: Tagessoll, Arbeitstage, Pausenabzug,
„Vergessen?“ und Abendfrage. Eine Änderung gilt sofort; darunter steht, wann
das Soll heute erreicht ist. Danach folgt je Abschnitt eine Kachel mit den
aktuellen Werten und **Bearbeiten**:

- **Allgemein**: Person & Arbeitsweg, Benachrichtigungen mit **Test senden**,
  Dashboard-Link.
- **Arbeitszeit & Arbeitstage**: Tagessoll & Pausen mit Vorschau „Soll heute
  erreicht um …“, Arbeitstage, Feiertage & Abwesenheit.
- **Erkennung**: Laptop, Büro-Zone und Dienstreise, jeweils mit dem aktuellen
  Zustand (z. B. „Jetzt: home seit 08:12“).
- **Dienstwagen & Steuer**: Dienstwagen, **Dienstreisen und Verpflegung**
  (Erstattung, Frühstück) und **Steuerjahre**. Jedes Jahr zeigt
  „Standard“ oder „angepasst“; beim Bearbeiten steht der Standardwert unter
  jedem Feld, „Auf Standard zurücksetzen“ verwirft die Änderungen. Weitere
  Jahre lassen sich hinzufügen.
- **Aktionen je Ort**.

Gespeichert wird mit derselben Prüfung wie im Dialog; Fehler stehen direkt am
Feld. Nur Administratoren können ändern, alle anderen sehen die Werte.

Dashboards, die eine ältere Version angelegt hat, ändert die Integration nicht
von selbst. Stattdessen erscheint unter Einstellungen → System → Reparaturen
**„Neue Ansicht ‚Einstellungen‘ für das Dashboard“**: Bestätigen hängt die
Ansicht an, Ignorieren lässt alles, wie es ist. Die Karte
„Arbeitszeit: Einstellungen“ kannst du auch selbst in jedes Dashboard setzen.

### Karten

Die Karten werden mit der Integration geladen; eine Ressource musst du nicht
eintragen. Unter „Karte hinzufügen“ findest du sie als „Arbeitszeit: …“.

| Karte | Inhalt | Optionen |
| --- | --- | --- |
| `custom:arbeitszeit-steuer-status-card` | Eingestempelt seit, Netto heute, „Soll erreicht“, Saldo Woche, Sitzungen, Dienstwagen-Ankunft, Tagestyp mit „Ändern“; Buttons Homeoffice, Büro, Dienstreise, Feierabend sowie Urlaub, Krank, Frei | `title`, `show_buttons: false` |
| `custom:arbeitszeit-steuer-suggestions-card` | Offene Vorschläge mit denselben Antworten wie die Benachrichtigung, inkl. „Andere Zeit …“ und „Zeiten korrigieren …“; ohne Vorschlag unsichtbar | `title`, `show_empty: true` |
| `custom:arbeitszeit-steuer-correction-card` | Reiter **Sitzungen**: Tag wählen, Sitzungen und Pausen bearbeiten ✎ oder entfernen 🗑 (mit Rückfrage und Begründung), laufende Sitzung **verwerfen**, Sitzung oder Pause nachtragen; an Reisetagen die **Dienstreise** mit Pauschale des Tages, bearbeiten (Mahlzeiten und Ort je Tag, Erstattung) oder nachtragen. Reiter **Tagestyp** (inkl. Dienstwagen), **Export** und **Import** (Excel, siehe [Import aus Excel](#import-aus-excel)) | `title`, `tab: day_type` (auch `export`, `import`) |
| `custom:arbeitszeit-steuer-tax-card` | 180-Fahrten-Anzeige (grün unter 150, gelb ab 150, rot ab 180), Tage und Beträge, Dienstreisen mit Verpflegungspauschalen, Kürzung, Erstattung und absetzbarem Betrag, laufende Dreimonatsfristen je Ort, Hinweis „keine Steuerberatung“ | `year: current` oder `previous`, `warning: 150` |
| `custom:arbeitszeit-steuer-settings-card` | Alle Einstellungen: häufige oben, darunter Kacheln je Abschnitt mit Bearbeiten (siehe [Einstellungen im Dashboard](#einstellungen-im-dashboard)) | `title` |
| `custom:arbeitszeit-steuer-entity-card` | Hülle für jede Standardkarte mit `@schlüssel` statt Entity-ID | `card: {…}` |

Entfernen bedeutet: Das Original bleibt im Journal, der Tag wird neu
abgeschlossen. Eine verworfene laufende Sitzung zählt nicht als Arbeitszeit,
die Ende-Aktionen des Orts laufen wie beim Ausstempeln.

### Verweise auf Entitäten

Das Dashboard enthält **keine Entity-IDs**. Die Karten fragen die Integration
über die eindeutige ID (`unique_id`), welche Entität gemeint ist. Darum
funktioniert alles weiter, wenn du Entitäten umbenennst, einem Bereich
zuordnest oder die Systemsprache anders ist.

Für Standardkarten (Kachel, Messanzeige, Statistik …) gibt es die Hülle:

```yaml
type: custom:arbeitszeit-steuer-entity-card
card:
  type: tile
  entity: "@work_today"
```

Jeder Text der Form `"@schlüssel"` in `card` wird ersetzt. Ist die Entität
deaktiviert, blendet sich die Karte aus.

| Schlüssel | Entität |
| --- | --- |
| `work_today`, `work_week`, `work_month`, `work_year` | Netto heute, Woche, Monat, Jahr |
| `saldo_week`, `saldo_month`, `saldo_year` | Saldo |
| `current_session`, `target_reached`, `open_suggestions` | Laufende Sitzung, Soll erreicht um, offene Vorschläge |
| `today_mode`, `work_active`, `work_location`, `day_type_today` | Heute, Arbeit aktiv, Arbeitsort, Tagestyp heute |
| `apple_home_homeoffice`, `apple_home_office`, `apple_home_business_trip` | Stempel-Schalter für Apple Home |
| `workday_today`, `forgotten` | Heute Arbeitstag, Ausstempeln vergessen |
| `daily_target_hours`, `workday_mon` … `workday_sun`, `break_auto`, `reminder_time`, `evening_enabled`, `evening_time` | Einstellungen: Tagessoll, Arbeitstage, Pausenabzug, „Vergessen?“, Abendfrage |
| `tax_current.<x>`, `tax_previous.<x>` | Steuer laufendes Jahr / Vorjahr; `<x>`: `home_office_days`, `office_days`, `company_car_trips`, `business_trip_days`, `vacation_days`, `sick_days`, `home_office_allowance`, `commute_allowance`, `flat_rate_value`, `single_trip_value`, `difference`, `remaining_trips` |

Die Konfiguration des Dashboards steht auch unter
[`examples/lovelace/arbeitszeit.yaml`](examples/lovelace/arbeitszeit.yaml).
Für ein eigenes Dashboard: `create_dashboard` mit `nur_konfiguration: true`
ausführen und die Antwort im Rohkonfigurationseditor einfügen.

Klappt das automatische Anlegen nicht (z. B. nach einer Änderung in Home
Assistant), erscheint unter Einstellungen → Reparaturen ein Hinweis mit dem
Weg von Hand. Die Karten funktionieren trotzdem.

## Arbeitszeit, Pausen und Saldo

- **Brutto**: Summe der Sitzungen.
- **Pause**: Lücken zwischen Sitzungen und nachgetragene Pausen. Die Lücke
  beim Ortswechsel zählt mit.
- **Pausenabzug**: Ist die Arbeitszeit über 6 h, gelten 30 min, über 9 h
  45 min. Ist weniger Pause erfasst, wird auf die volle Pause aufgerundet
  (abschaltbar). Beispiel: 9:20 h Brutto mit 20 min Pause → 45 min Abzug.
- **Netto** = Brutto − Pausenabzug.
- **Soll**: Tagessoll an geplanten Arbeitstagen. Feiertage, Urlaub und
  Krankheit sind neutral (Soll 0). Arbeit an einem Feiertag zählt ganz als
  Plus. Ein als **„Frei“** markierter Arbeitstag behält das Soll
  und **verringert den Saldo** (Gleitzeittag).
- **Saldo** Woche, Monat und Jahr zählt die abgeschlossenen Tage **bis
  gestern**. Der laufende Tag zählt erst nach dem Abschluss um 23:55.
- **Soll erreicht um**: Wann Soll plus nötige Pause erreicht sind. Die
  bisherigen Sitzungen werden angerechnet, Lücken zählen als Pause.

## Tagestyp, Feiertage und Abwesenheit

### Arbeitsort und Tagestyp

Beides gibt es, weil es Verschiedenes beschreibt:

| | Arbeitsort | Tagestyp |
| --- | --- | --- |
| Gilt für | eine **Sitzung** | einen **Kalendertag** |
| Wie oft | mehrere je Tag (z. B. 8–12 Büro, 13–17 Homeoffice) | einer je Tag |
| Werte | Büro, Homeoffice, Dienstreise | dazu Urlaub, Krank, Feiertag, Frei |
| Wofür | Stempeln, Arbeitszeit | Steuer: Homeoffice-, Büro-, Dienstreise- und Dienstwagentage |

Im Alltag brauchst du nur die Auswahl **„Heute“** bzw. die Knöpfe der
Status-Karte. Der Tagestyp steht auf „Automatisch“ und ergibt sich aus den
Sitzungen. Von Hand setzt du ihn nur für Urlaub, Krank und Frei, für einen
Feiertag, den dein Kalender nicht kennt, oder für eine
steuerliche Korrektur (z. B. Büro-Sitzung, die als Dienstreise zählen soll).
Die Status-Karte zeigt ihn als „Tag: Automatisch (Büro)“ mit „Ändern“.

Startest du über „Heute“ oder die Ort-Knöpfe der Status-Karte eine Sitzung an einem Tag, den du von Hand auf
Urlaub, Krank oder Frei gesetzt hattest, geht der Tagestyp zurück auf
„Automatisch“. Eine Korrektur auf Büro, Homeoffice oder Dienstreise bleibt,
„Feiertag“ auch.

### Regeln

Ohne manuelle Wahl ergibt sich der Tagestyp aus den Sitzungen. Es gilt
**Büro vor Dienstreise vor Homeoffice**: Eine Büro-Sitzung macht den Tag zum
Bürotag. Ohne Sitzungen ist der Tag „Feiertag“ oder „Frei“.

- **Abwesenheitskalender** setzen per Stichwort Urlaub, Krank oder Frei. Das
  Stichwort trifft am **Wortanfang**: „Urlaub“ erkennt „Urlaub“ und
  „Urlaubstag“, aber nicht „Sonderurlaub“. Mehrere Stichworte trennst du mit
  Komma.
- Eine **manuelle Wahl** (Select „Tagestyp heute“, Service `set_tagestyp`)
  geht immer vor. „Automatisch“ hebt sie auf.
- Wird an einem Urlaubs-, Krank- oder freien Tag gearbeitet, zählt der Tag
  als Arbeitstag. Es kommt ein Hinweis, der Originaltyp bleibt im Attribut
  `ueberschriebener_tagestyp` sichtbar.

### Feiertage

Ein **Feiertag** hat kein Soll und verringert den Saldo nicht. **„Frei“** ist
dagegen ein Gleittag: Das Soll bleibt, der Tag zählt ins Minus. Damit ein
Feiertag erkannt wird, braucht die Integration mindestens eine dieser Quellen:

| Quelle | Erkennt |
| --- | --- |
| **Feiertagskalender** aus der Integration „Feiertag“ | gesetzliche Feiertage mit Namen; jeder Eintrag zählt |
| **Jedes Jahr frei** (Einstellungen → Feiertage & Abwesenheit) | Heiligabend und Silvester zum Ankreuzen, weitere feste Tage als TT.MM. Sie sind keine gesetzlichen Feiertage und fehlen deshalb im Kalender |
| **Workday-Sensor** | jeden Arbeitstag, an dem er „aus“ ist, ohne Namen |
| **Von Hand** (Tagestyp „Feiertag“) | einzelne Tage, z. B. einen regionalen Feiertag |

- **Nachträglich erkannt:** Einmal am Tag sieht die Integration für die letzten
  fünf Wochen nach, ob ein Feiertag fehlt, etwa weil der Kalender nicht
  erreichbar oder Home Assistant aus war. Der Saldo wird dann korrigiert.
- **Geänderte Einstellungen** gelten auch für die letzten 12 Monate. Wählst du
  einen anderen Feiertagskalender oder ein Kreuz bei „Jedes Jahr frei“ ab,
  haben die betroffenen Tage wieder ihr Soll. Sollen sie Feiertage bleiben,
  setze sie von Hand. Entfernst du den Kalender ganz, bleiben erkannte
  Feiertage erhalten.
- Geändert werden nur Tage mit Tagesabschluss. Tage vor der Installation
  bleiben unberührt.
- Vergangene Tage kann die Integration nur bei einem Sensor der Integration
  „Workday“ nachfragen. Bei anderen Sensoren zählen nur Tage, an denen Home
  Assistant lief.
- Wähle in der Integration „Feiertag“ keine Kategorie für Schulferien, sonst
  zählt jeder Ferientag als Feiertag.
- Fällt ein Feiertag in den **Urlaub**, zeigt der Tag weiter „Urlaub“, kostet
  aber keinen Urlaubstag.
- Halbe freie Tage gibt es nicht.
- Die Auswahl „Heute“ zeigt an Feiertagen weiter `free`. „Tagestyp heute“
  zeigt `holiday`.

## Steuer

Grundlage sind die Bürotage, Homeoffice-Tage und Fahrten des Jahres. Die
Sätze stehen zentral in `tax_params.py` (2025, 2026, 2027; spätere Jahre
übernehmen die letzten Werte). In den Optionen lassen sie sich je Jahr
überschreiben.

**2027** gelten nach dem Stand vom Dezember 2026 dieselben Sätze wie 2026. Die
Einkommensteuerreform 2027 ist noch nicht beschlossen. Der darin geplante
höhere Arbeitnehmer-Pauschbetrag (1.430 € statt 1.230 €) ändert die Beträge
hier nicht: Die Integration rechnet ohne ihn.

| Position | Berechnung (Standard 2026 und 2027) |
| --- | --- |
| Homeoffice-Pauschale | 6 € je Homeoffice-Tag, höchstens 210 Tage |
| Entfernungspauschale | Bürotage × Entfernung × 0,38 € (2025: 0,30 € bis km 20, 0,38 € ab km 21) |
| Geldwerter Vorteil 0,03 % | Listenpreis × Faktor × 0,03 % × km × Monate (bis heute und hochgerechnet) |
| Geldwerter Vorteil 0,002 % | Listenpreis × Faktor × 0,002 % × km × Fahrten, höchstens 180 Fahrten |
| Differenz | 0,03 % minus 0,002 %; positiv = Einzelbewertung günstiger |

- Der Bruttolistenpreis wird auf volle 100 € abgerundet.
- Der **E-Auto-Faktor** ist 1 (Verbrenner), 0,5 oder 0,25. Er hängt von
  Antrieb, Preisgrenze und Zulassungsjahr ab; prüfe ihn selbst.
- **Monate mit Dienstwagen** (Steuerparameter je Jahr) für Jahre, in denen der
  Wagen nicht das ganze Jahr da war.
- Die Einzelbewertung muss beim Arbeitgeber bzw. in der Steuererklärung
  beantragt und belegt werden. Ob sie sich lohnt, entscheidet erst das ganze
  Jahr.

## Dienstreisen und Verpflegung

Für die Steuererklärung zählt bei Dienstreisen die **Abwesenheit von der
Wohnung und der ersten Tätigkeitsstätte**, nicht die Arbeitszeit. Die
Integration erfasst darum je Dienstreise eine **Reise** mit Abfahrt und
Rückkehr, getrennt von den Sitzungen.

**Erfassung**

- Startet eine Dienstreise-Sitzung (Kalender, Entfernungsregel, Auswahl
  „Heute“, Apple Home, Vorschlag oder Service), beginnt die Reise:
  - Bist du schon unterwegs, gilt das Verlassen der Home-Zone heute als
    Abfahrt, nach einer Büro-Sitzung deren Ende (Fahrt ab dem Büro), sonst
    der Start der Sitzung.
  - Bist du noch zu Hause, beginnt die Reise, sobald du die Home-Zone
    verlässt.
- Die Reise endet, wenn du **nach Hause kommst**. Ausstempeln im Hotel
  beendet sie nicht; so wird eine Reise mit Übernachtungen eine Reise.
- Danach kommt eine Info, z. B. „Dienstreise 15.–17.12. erfasst: Mehrtägig
  in Hamburg, 07:10 bis 18:40. Pauschalen 14 € + 28 € + 14 €, Frühstück
  2× 5,60 € = −11,20 €, zusammen 44,80 € (vom Arbeitgeber erstattet).“ Die
  Frage „Dienstreise beendet um …?“ für die Arbeitszeit bleibt.
- Verpasst Home Assistant die Rückkehr (z. B. Neustart), schließt die
  Integration die Reise beim Start oder um Mitternacht zur Zeit, seit der du
  zu Hause bist.

**Berechnung** (Inland, § 9 Abs. 4a EStG, Werte 2025 bis 2027)

| Fall | Pauschale |
| --- | --- |
| Eintägig, mehr als 8 Stunden abwesend | 14 € |
| Über Nacht ohne Übernachtung, zusammen mehr als 8 Stunden | 14 € am Tag mit der längeren Abwesenheit |
| Mit Übernachtung: An- und Abreisetag | je 14 €, ohne Mindestdauer |
| Mit Übernachtung: Tag dazwischen (24 h) | 28 € |
| Gestelltes Frühstück | −20 % von 28 € = −5,60 € |
| Gestelltes Mittag- oder Abendessen | je −40 % von 28 € = −11,20 € |

- Je Tag wird höchstens bis 0 € gekürzt.
- **Übernachtung** erkennt die Integration an der Rückkehr an einem späteren
  Tag. Für „über Nacht ohne Übernachtung“ stellst du sie auf „Nein“.
- **Frühstück**: Standard ist „bei Übernachtung meist gestellt“, also am
  Morgen nach jeder Nacht. Mahlzeiten lassen sich je Tag ändern.
- **Erstattung**: Standard ist „volle Pauschalen“. Dann ist nichts absetzbar,
  und die Werte dienen zur Kontrolle der Reisekostenabrechnung. Mit „Keine“
  ist alles absetzbar; ein abweichender Betrag lässt sich je Reise eintragen.
- Eine Reise über den Jahreswechsel zählt jeden Tag in seinem Jahr.
- Die Beträge und Prozentsätze stehen in den Steuerparametern je Jahr und
  lassen sich dort ändern.

**Ändern**: In der Korrektur-Karte steht an jedem Reisetag die Reise mit der
Pauschale des Tages. Über den Stift änderst du Abfahrt, Rückkehr,
Übernachtung, Mahlzeiten je Tag (Frühstück, Mittag, Abend), Ort je Tag,
Erstattung und Notiz. „Dienstreise nachtragen“ legt eine Reise an, der
Papierkorb entfernt sie. Dasselbe geht mit dem Service `correct_trip`. Wie bei
Sitzungen bleibt das Original im Protokoll.

### Ort und Dreimonatsfrist

Verpflegungspauschalen gibt es nur für die ersten drei Monate einer längeren
Tätigkeit an derselben Tätigkeitsstätte (§ 9 Abs. 4a Satz 6 und 7 EStG). Die
Integration merkt sich dafür den Ort jedes Reisetags.

**Ort erfassen**

- Mit dem **Adress-Sensor** des Dienstwagens (Dienstwagen & Steuer →
  Dienstwagen) kommt der Ort automatisch. Es zählt die Stadt, in der das
  Auto während der Arbeitszeit (Dienstreise-Sitzungen) am längsten steht,
  also nicht das Hotel am Abend.
- Der Sensor muss eine Adresse mit Postleitzahl liefern, z. B.
  „Musterstraße 1, 20095 Hamburg, Deutschland“. Bei der Skoda-Integration
  steht sie im Attribut `parking_address` des Trackers; daraus macht ein
  Template-Sensor einen eigenen Sensor:
  `{{ state_attr('device_tracker.mein_auto', 'parking_address') }}`.
- Ist auch die **Dienstwagen-Position** gewählt, zählt die Fahrzeit nicht mit
  (der Tracker meldet dann „unbekannt“), ebenso Zeit zu Hause und im Büro.
- Ohne Dienstwagen trägst du den Ort in der Korrektur-Karte ein, je Tag oder
  für alle Tage. Dort änderst du auch einen falsch erkannten Ort.
- Stadt und Straße bleiben in Home Assistant. Es wird kein Kartendienst
  gefragt.

**So wird die Frist berechnet**

| Regel | Beispiel |
| --- | --- |
| Beginn: erster Tag der ersten Woche (Mo–So) mit mindestens drei Arbeitstagen am selben Ort | Mo 02.03. bis Mi 04.03. in Hamburg → Beginn 02.03. |
| Ende: nach drei Monaten, auch wenn du später nur ein oder zwei Tage je Woche dort bist | Beginn 02.03. → letzter Tag mit Pauschale 01.06. |
| Neubeginn: nach mindestens vier Wochen ohne Arbeitstag am Ort, egal warum (auch Urlaub oder Krankheit) | zuletzt Fr 05.06. dort → neue Frist bei einem Einsatz ab 04.07. |

- Ein Tag mit Ort zählt als Arbeitstag, wenn es eine Sitzung gibt oder er ein
  regulärer Arbeitstag ist. Ein freies Wochenende im Hotel zählt nicht.
- Reisetage ohne eigenen Ort (z. B. nur Anreise) richten sich nach dem
  nächstgelegenen Arbeitstag der Reise.
- Die Frist wird immer aus den Reisen berechnet. Korrigierst du einen Ort,
  ändern sich Frist und Beträge sofort.

**Warnung und Ablauf**

- Etwa **zwei Wochen vor dem Ende** kommt um 9 Uhr einmal eine
  Benachrichtigung, z. B. „Hamburg: Dreimonatsfrist endet am 01.06. Danach
  gibt es keine Verpflegungspauschale mehr.“ Warst du dort an mehreren
  Straßen, nennt sie diese. Warst du seit vier Wochen nicht mehr dort, kommt
  keine Warnung.
- Die Steuer-Karte zeigt die laufenden Fristen je Ort.
- Nach dem Ende ist die Pauschale automatisch **0 €**, mit dem Hinweis
  „Dreimonatsfrist abgelaufen“. Zahlt der Arbeitgeber weiter, ist diese
  Erstattung nicht mehr steuerfrei.

**Mehrere Kunden in einer Stadt** sind steuerlich meist verschiedene
Tätigkeitsstätten. Weil der Parkplatz wechselt, vergleicht die Integration nur
die Stadt und ist damit strenger als das Gesetz. Trenne die Kunden im
Ortsfeld, z. B. „Hamburg – Kunde A“ und „Hamburg – Kunde B“; dann hat jeder
seine eigene Frist. Für einzelne Reisen lässt sich die Frist mit
„Dreimonatsfrist gilt für diese Reise nicht“ abschalten. Solche Reisen zählen
auch nicht für die Frist am Ort.

**Ältere Reisen** (vor Version 0.7.0) haben noch keinen Ort. Arbeitest du
gerade länger an einem Ort, trage ihn bei den Reisen der letzten Monate nach.
Sonst beginnt die Frist zu spät.

**Grenzen**

- Die **Dreimonatsfrist** hängt am eingetragenen Ort. Ob zwei Einsätze
  steuerlich dieselbe Tätigkeitsstätte sind, entscheidet die Integration
  nicht.
- **Auslandsreisen** mit ihren Ländersätzen werden nicht berücksichtigt.
- Übernachtungs- und Fahrtkosten erfasst die Integration nicht.
- Die Auswertung ist eine Hilfe und ersetzt keine Steuerberatung.

## Reparaturen „Tag prüfen“

Unter **Einstellungen → System → Reparaturen** erscheint ein Hinweis für einen Tag der
letzten 31 Tage (bis gestern), wenn

- ein Vorschlag (Start, Ende oder „Vergessen?“) unbeantwortet abgelaufen ist.
  Hast du die Abendfrage des Tages mit „Stimmt“ beantwortet oder den Tag
  danach korrigiert, gilt er als geprüft;
- mehr als 10 Stunden netto erfasst sind.

Der Hinweis zeigt die erfassten Sitzungen. **„Stimmt so“** merkt sich den Tag
als geprüft. **„Zeiten korrigieren“** ersetzt alle Sitzungen des Tages durch
die eingegebenen Zeiten, z. B. `8:00-12:00, 12:30-16:45`; das Original bleibt
im Protokoll. Ältere Tage verschwinden von selbst.

## Services

Alle Services stehen unter **Entwicklerwerkzeuge → Aktionen** und haben
deutsche Felder. Zeiten akzeptieren dieselben Formate wie die
Benachrichtigungen.

| Service | Zweck | Beispiel |
| --- | --- | --- |
| `arbeitszeit_steuer.start` | Einstempeln (beendet eine Sitzung an anderem Ort); `rueckmeldung: true` bestätigt per Benachrichtigung | `ort: office`, `zeitpunkt: "7:55"` |
| `arbeitszeit_steuer.stop` | Ausstempeln; mit `rueckmeldung: true` Bestätigung und ohne laufende Sitzung „Nicht eingestempelt“ statt Fehler | `zeitpunkt: "16:30"` |
| `arbeitszeit_steuer.set_tagestyp` | Tagestyp, auch rückwirkend; Rad statt Dienstwagen | `datum: 2026-03-02`, `typ: vacation` / `dienstwagen_genutzt: nein` |
| `arbeitszeit_steuer.correct_session` | Sitzung nachtragen, ändern (`sitzung_id`) oder löschen (`loeschen: true`); die laufende Sitzung wird dabei verworfen | `datum`, `start`, `ende`, `ort`, `begruendung` |
| `arbeitszeit_steuer.correct_trip` | Dienstreise nachtragen, ändern (`reise_id`), löschen (`loeschen: true`) oder die laufende mit `rueckkehr` beenden | `abfahrt: "2026-12-15 07:10"`, `rueckkehr: "2026-12-17 18:40"`, `mahlzeiten: "2026-12-16=f, 2026-12-17=fm"`, `erstattet: 44.8`, `orte: "2026-12-15=Hamburg, 2026-12-16=Bremen"` oder `orte: Hamburg`, `ohne_dreimonatsfrist: true` |
| `arbeitszeit_steuer.add_pause` | Pause als Zeitraum oder Dauer nachtragen oder löschen (`pause_id`, `loeschen: true`) | `start: "12:00"`, `ende: "12:40"` oder `dauer: 30` |
| `arbeitszeit_steuer.respond_suggestion` | Vorschlag beantworten (ohne ID: neuester) | `antwort: confirm` |
| `arbeitszeit_steuer.export` | CSV-Export | `von: 2026-01-01`, `bis: 2026-12-31` |
| `arbeitszeit_steuer.import_csv` | Altdaten aus dem YAML-Paket | `datei: sitzungen.csv` |
| `arbeitszeit_steuer.create_dashboard` | Dashboard neu anlegen oder nur die Konfiguration zurückgeben | `url_path: arbeitszeit-steuer`, `nur_konfiguration: true` |
| `arbeitszeit_steuer.status` | Heutiger Status als Antwort (Werte des Kurzstatus) und als Benachrichtigung | `benachrichtigen: false` |
| `arbeitszeit_steuer.create_scripts` | Skripte für die Companion-App in `scripts.yaml` anlegen oder nur zurückgeben | `nur_konfiguration: true` |

Mögliche Antworten für `respond_suggestion`: `confirm`, `minus_5`,
`plus_5`, `pause`, `finished`, `stop_now`, `no_car`, `ignore`, `homeoffice`,
`office`, `business_trip`, `other_location`, `cancel` sowie `time` und
`ranges` mit dem Text im Feld `eingabe` (z. B. `8:05` bzw.
`8:00-12:00, 12:30-16:45`). Die IDs von Sitzungen und Pausen zeigt die
Korrektur-Karte.

Weitere Beispiele, etwa Heizung, Zuhause-Modus und Urlaubsmodus, stehen in
[docs/automationen.md](docs/automationen.md). Beispiel-Automation, die beim
Verlassen des Hauses nach 18 Uhr ausstempelt:

```yaml
automation:
  - alias: Ausstempeln beim Verlassen nach 18 Uhr
    triggers:
      - trigger: state
        entity_id: person.ich
        from: home
    conditions:
      - condition: time
        after: "18:00:00"
      - condition: state
        entity_id: switch.arbeitszeit_arbeit_aktiv
        state: "on"
    actions:
      - action: arbeitszeit_steuer.stop
```

## Export und Import

**Export** (`export`) schreibt nach `/config/arbeitszeit_steuer/export/`:

- `sitzungen_<von>_<bis>.csv`: `Datum;Start;Ende;Minuten;Ort;Quelle;Quelle Ende;Notiz;ID`.
  Die ersten fünf Spalten entsprechen dem alten YAML-Paket.
- `tage_<von>_<bis>.csv`: Tagestyp, Brutto, Pausen, Netto, Soll, Saldo,
  Dienstwagen, Kilometer, Feiertag, unbestätigte Vorschläge, Revision.
- `reisen_<von>_<bis>.csv`: Dienstreisen je Kalendertag mit Abfahrt,
  Rückkehr, Art, Ort, Abwesenheit, Pauschale, Mahlzeiten, Kürzung,
  Erstattung, absetzbarem Betrag, Dreimonatsfrist (abgelaufen/ausgenommen)
  und Notiz.
- `steuer_<jahr>.csv`: Steuerübersicht mit Hinweis, inklusive Dienstreisen
  und Verpflegungspauschalen.

Format: Semikolon, Dezimalkomma, UTF-8 mit BOM. Numbers und Excel öffnen die
Dateien direkt.

### Import aus Excel

Im Dashboard: Korrektur-Karte → Reiter **Import** → „Excel-Datei wählen“.
Gespeichert wird erst, wenn du die Vorschau bestätigst.

**Welche Tabellen gehen?** `.xlsx`-Dateien (auch `.xlsm`) mit Überschriften,
in einer dieser Formen:

| Form | Beispiel |
| --- | --- |
| Eine Zeile je Sitzung | `Datum`, `Beginn`, `Ende`, dazu nach Wunsch `Pause`, `Ort`, `Notiz` |
| Eine Zeile je Stempelung | eine Spalte mit „Start“/„Ende“ (oder „Kommen“/„Gehen“), `Datum und Zeit`, `Ort` |

- **Spalten** erkennt die Integration an deutschen und englischen
  Überschriften, Start/Ende-Spalten und das Datum auch am Inhalt. Was sie
  nicht erkennt, ordnest du einmal zu; mit dem Import merkt sie es sich.
  Andere Spalten wie Soll und Ist bleiben unbeachtet.
- **Orte** ordnet sie Homeoffice, Büro und Dienstreise zu („Auswärts“ und
  „Kunde“ gelten als Dienstreise). Du kannst jede Zuordnung ändern oder
  Einträge mit einem bestimmten Ort auslassen.
- **Alte `.xls`-Dateien** und Dateien mit Kennwort speicherst du vorher als
  „Excel-Arbeitsmappe (.xlsx)“ ohne Kennwort.

**Die Vorschau** zeigt neue und schon vorhandene Tage, Tage mit anderen
Zeiten und Zeilen, die sich nicht lesen lassen, etwa einen Start ohne Ende.

- Vorhandene Zeiten bleiben, außer du wählst beim Tag **„durch Excel
  ersetzen“**. Dann ersetzt die Datei alle Sitzungen des Tages, und seine
  Pausen, wenn die Datei eine Pausenspalte hat.
- Dieselbe Datei kannst du mehrmals importieren; vorhandene Sitzungen werden
  übersprungen.
- Zeiten in der Zukunft und eine laufende Sitzung lässt der Import aus.
- Von Dienstreisen kommt nur die Arbeitszeit. Für die Verpflegungspauschale
  fehlen Abfahrt und Rückkehr; die Vorschau nennt diese Tage zum Nachtragen.
- Der gesetzliche Pausenabzug der Integration gilt auch für importierte Tage.
  Die Nettozeit kann deshalb von der Ist-Spalte der Datei abweichen.
- **Saldo und Steuerwerte** der importierten Tage ändern sich rückwirkend.

**Rückgängig:** Unter „Letzte Importe“ nimmst du einen Import als Ganzes
zurück. Ersetzte Zeiten kommen wieder; was du nach dem Import selbst
geändert hast, bleibt.

Die Datei wird nur zum Lesen hochgeladen und danach gelöscht. Größen: bis
10 MB und 20.000 Zeilen.

### Import der alten CSV-Dateien

Der Dienst `import_csv` liest die CSV-Dateien des YAML-Pakets aus
`/config/arbeitszeit_steuer/import/`. Das Format wird erkannt:

- Sitzungen `Datum;Start;Ende;Minuten;Ort`. Ist das Ende vor dem Start,
  begann die Sitzung am Vortag.
- Tage `Datum;Tagestyp;Stunden;Kilometerstand`. „Feiertag“ wird übernommen. „Frei“ war der Standard des
  alten Pakets und wird nicht übernommen.

Der Import ist wiederholbar: Vorhandenes wird übersprungen, Überschneidungen
werden gemeldet. Ein absoluter Pfad funktioniert nur, wenn er unter
`allowlist_external_dirs` erlaubt ist.

## Datenhaltung

- `/.storage/arbeitszeit_steuer.journal_<jahr>`: Journal je Jahr
  (append-only). Korrekturen sind neue Einträge mit Verweis auf das
  Original.
- `/.storage/arbeitszeit_steuer.state`: laufende Sitzung, offene Vorschläge,
  letzter abgeschlossener Tag, ob das Dashboard angelegt wurde, die letzten
  20 Excel-Importe (für „Rückgängig“), gemerkte Zuordnungen und mit welchen
  Einstellungen Feiertage zuletzt nachgelesen wurden.
- Das Dashboard speichert Home Assistant wie jedes andere
  (`/.storage/lovelace.…`).
- **Tagesabschluss** um 23:55 Uhr. War Home Assistant aus, werden fehlende
  Tage beim Start nachgeholt. Eine Sitzung über Mitternacht wird geteilt.
- Die Dateien sind Teil der normalen Home-Assistant-Sicherung.

## Skizzen

Die UI-Skizzen aus der Planung liegen unter [`docs/skizzen`](docs/skizzen/README.md):
Funktionsüberblick, Benachrichtigungen, Einrichtung, Entitäten und Dashboard.

## Fehlerbehebung

**„Konfigurationsfehler“ oder „Custom element doesn't exist:
arbeitszeit-steuer-…“ auf dem Dashboard**

Home Assistant lädt die Karten der Integration nur, wenn die Seite komplett
geladen wird, nicht beim Wiederverbinden nach einem Neustart. Nach der
Installation oder einem Update zeigen offene Seiten darum diesen Fehler, bis
du sie neu lädst:

- Browser: **Strg+Umschalt+R** (Mac: **Cmd+Umschalt+R**).
- Companion-App: die App ganz schließen und wieder öffnen.

Die Integration erinnert nach jeder neuen Kartenversion einmal mit einer
Benachrichtigung daran. Bleibt der Fehler, prüfe unter Einstellungen →
System → Protokolle, ob „Arbeitszeit & Steuer“ geladen ist.

**Eine Einstellung wirkt nicht**

Die Einstellungen der Seite „Einstellungen“ und der Entitäten (Tagessoll,
Arbeitstage, Pausenabzug, Uhrzeiten) gelten sofort. Alle anderen laden die
Integration kurz neu; das dauert ein bis zwei Sekunden.

## Entwicklung

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
ruff check . && ruff format --check .
pytest

# Karten im Browser (Node 20+)
npm install --no-save playwright && npx playwright install chromium
node tests/frontend/cards.test.cjs
```

Die Tests nutzen `pytest-homeassistant-custom-component`. Sie decken Logik,
Speicher, Services, Config Flow, Entitäten, Erkennung, Benachrichtigungen,
Export, Import, Dashboard, Einstellungsseite und WebSocket-Befehle ab. Die
Karten prüft ein Browser-Test mit nachgebildetem `hass`-Objekt (Deutsch,
Englisch, umbenannte Entität, Einstellungen nur lesend). Die Daten der
Einstellungskarte stammen aus dem Backend; nach Änderungen an Optionen oder
Übersetzungen erzeugt `UPDATE_FIXTURES=1 pytest tests/test_settings_page.py`
die Datei `tests/frontend/settings.json` neu. Für den Excel-Import gilt
dasselbe mit `tests/test_excel_import.py` und `tests/frontend/import.json`;
Testdateien enthalten nur erfundene Zeiten.

## Lizenz

[Apache License 2.0](LICENSE)
