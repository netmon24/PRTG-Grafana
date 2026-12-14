> Diese Seite ist eine Kopie von `docs/datenfluss.md` im Repository. Änderungen bitte dort machen, das Wiki wird daraus neu erzeugt.

# Datenfluss: von PRTG bis InfluxDB

English: [Data flow](Data-Flow)

Diese Seite zeigt, was der Collector in jedem Lauf tut: Daten aus PRTG holen, aufbereiten und in InfluxDB ablegen. Gemeint ist der laufende Betrieb. Die Einrichtung (Buckets, Schlüssel, Dashboards) übernimmt das Portal einmalig beim Anlegen eines Kunden.

```mermaid
flowchart TD
  A["1 Konfiguration lesen<br/>Portal-Datenbank, nur lesend, alle 5 s geprüft"] --> B["2 Je Core ein eigener Lauf<br/>Takt 60 s, Frist 3 × Takt"]
  B --> C["3 Inventar abrufen<br/>Probes, Gruppen, Geräte, Sensoren"]
  C --> D["4 Filtern und DNS-Namen<br/>Tags, Gruppen, Sensortypen, Namensmuster"]
  D --> E["5 Kanalwerte abrufen<br/>last_measurement der gefilterten Sensoren"]
  E --> F["6 Datenpunkte bauen<br/>fünf Messreihen"]
  F --> G["7 In InfluxDB schreiben<br/>Pakete zu 5000 Punkten"]
  P[("PRTG-Core<br/>API v2, nur lesend")] <-->|GET| C
  P <-->|GET| E
  G --> I[("InfluxDB<br/>Bucket prtg_kunde, 365 Tage")]
  I --> J["Stundenaufgabe<br/>Ausfallanteil je Gerät und Stunde"]
  J --> H[("Bucket prtg_kunde_1h")]
  I --> R(["Grafana liest per Flux"])
  H --> R
```

## Die Schritte

1. **Konfiguration lesen.** Der Collector liest Kunden, Server, Takt und Filter aus der Datenbank des Portals, nur lesend. Er prüft sie alle 5 Sekunden. Neue und geänderte PRTG-Server laufen ohne Neustart.
2. **Je Core ein eigener Lauf.** Jeder PRTG-Server hat seinen eigenen Takt (Standard 60 Sekunden, je Server einstellbar von 10 bis 300). Ein Lauf darf höchstens das Dreifache des Takts dauern. Ein Server mit Fehler hält die anderen nicht auf.
3. **Inventar abrufen.** Über `/api/v2/experimental` kommen Probes, Gruppen, Geräte und Sensoren, bis zu 3000 Objekte je Seite. Bei einer Serverantwort 5xx versucht der Collector es bis zu dreimal. Fehler 401, 403 und Lizenzfehler meldet er sofort.
4. **Filtern und DNS-Namen.** Die Abruffilter (Tags, Gruppen, Sensortypen, Namensmuster) wählen die Sensoren aus. Je Gerät sucht der Collector den DNS-Namen. Das Ergebnis merkt er sich eine Stunde, jede Suche darf höchstens 5 Sekunden dauern.
5. **Kanalwerte abrufen.** Der letzte Messwert der Kanäle der gefilterten Sensoren kommt dazu. Fällt dieser Abruf aus, bleiben die Statusdaten erhalten und der Fehler wird gemeldet.
6. **Datenpunkte bauen.** Aus den Daten entstehen die Messreihen der Tabelle unten.
7. **In InfluxDB schreiben.** Die Punkte gehen in Paketen zu 5000 in den Bucket `prtg_<kunde>`. Ist InfluxDB nicht erreichbar, geht dieser Abruf verloren und der nächste läuft von selbst weiter.

## Die Messreihen

| Messreihe | Inhalt |
|---|---|
| `prtg_sensor_status` | Status jedes Sensors, ein Punkt je Sensor und Abruf |
| `prtg_device` | Schlechtester Status je Gerät und Zahl der Sensoren mit Ausfall oder Warnung |
| `prtg_channel` | Aktueller Wert jedes Kanals |
| `prtg_tag_catalog` | Liste der PRTG-Tags, Grundlage der Tag-Auswahl in Grafana |
| `collector_run` | Selbstüberwachung: Dauer, gelesene Objekte, geschriebene Punkte, Fehlerzahl, letzter Fehler. Dashboard 1 zeigt sie je Server. |

Die Zeitstempel sind auf die Sekunde gerundet. Schreibt der Collector denselben Lauf noch einmal, überschreibt InfluxDB die Punkte, statt sie zu verdoppeln.

## Danach: Verdichtung und Anzeige

Eine Aufgabe in InfluxDB rechnet jede Stunde den Ausfallanteil je Gerät aus und legt ihn im Bucket `prtg_<kunde>_1h` ab. Grafana liest kurze Zeiträume aus den 60-Sekunden-Daten und lange Zeiträume aus diesen Stundenwerten. Nur so bleibt die Abfragezeit auch bei 365 Tagen im Rahmen.
