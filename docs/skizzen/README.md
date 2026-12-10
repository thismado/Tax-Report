# Skizzen

UI-Skizzen aus der Planung der Integration (Dezember 2026). Sie zeigen, wie
Einrichtung, Benachrichtigungen, Entitäten und Dashboard gedacht waren. Alle
Uhrzeiten und Zahlen sind Beispiele.

| Skizze | Inhalt |
| --- | --- |
| [Funktionsüberblick](01-funktionsueberblick.png) | Was die Integration kann, was aus dem YAML-Prototyp übernommen wurde |
| [Benachrichtigungen](02-benachrichtigungen.png) | Vorschläge auf dem iPhone: Einstempeln, Pause/Feierabend, Ortswechsel, Erinnerungen |
| [Einrichtung & Optionen](03-einrichtung.png) | Einrichtungsassistent in drei Schritten und die Optionen |
| [Geräte, Entitäten & Services](04-entitaeten.png) | Die drei Geräte, ihre Sensoren und die Services |
| [Dashboard](05-dashboard.png) | Beispiel-Dashboard aus Standardkarten |

## Abweichungen der Umsetzung

Die Skizzen sind der Planungsstand. Umgesetzt ist es mit diesen Unterschieden:

- **Phase 2 fehlt:** Der Abgleich mit dem PDF des Arbeitgebers
  (`compare_pdf`) ist nicht umgesetzt.
- **Sensornamen:** „Arbeitszeit heute/Woche/Monat/Jahr“ heißen im Gerät
  „Arbeitszeit“ nur „Heute/Woche/Monat/Jahr“
  (`sensor.arbeitszeit_heute` usw.). Der Anzeigename bleibt
  „Arbeitszeit Heute“.
- **Export:** Der Service `export` hat nur `von` und `bis`; das Format ist
  immer CSV.
- **Dashboard:** Das echte Beispiel liegt unter
  [`examples/lovelace/arbeitszeit.yaml`](../../examples/lovelace/arbeitszeit.yaml).
  Es ist in die Ansichten Heute, Saldo und Steuer aufgeteilt.

## Dateien

- `*.png`: die Skizzen als Bild (2-fache Auflösung).
- `quelle/`: die Original-Dateien der Design-Canvas (`*.dc.html`,
  `canvas.json`). Sie brauchen die Laufzeit der Canvas und zeigen im Browser
  allein nur Platzhalter.
