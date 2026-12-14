# PRTG-Grafana

Ihre PRTG-Daten, frei auswertbar: Dieses Paket von netmon24 holt Messwerte und Zustände aus einem oder mehreren PRTG-Servern, speichert sie ein Jahr lang und zeigt sie in 13 fertigen Grafana-Dashboards. Kunden und Kollegen bauen daraus eigene Ansichten, ohne etwas zu programmieren. PRTG wird nur gelesen.

Ein Verwaltungsportal im Browser richtet Kunden und PRTG-Server ein. Dateien bearbeiten müssen Sie dafür nicht.

## Anleitungen
- [[Ausrollen]]: Schritt für Schritt auf einen Server bringen (Docker oder Portainer), aktualisieren, sichern
- [[Betreiber-Handbuch]]: Der laufende Betrieb: Kunden, Zertifikate, Fehlersuche, Grenzen
- [[Tag-Anleitung]]: Eigene Ansichten über PRTG-Tags bauen
- [[Datenfluss]]: Was der Collector tut: von PRTG bis InfluxDB

## Auf einen Blick
- Fertige Images: `ghcr.io/netmon24/prtg-grafana:<Version>` (für Intel/AMD und ARM)
- Quelltext, Versionen und Änderungsprotokoll: im Repository `netmon24/PRTG-Grafana`
- Fragen und Fehler: bitte als Issue im Repository melden. Sicherheitslücken nicht öffentlich, sondern wie in `SECURITY.md` beschrieben.

---

# PRTG-Grafana (English)

Your PRTG data, free to analyze: this package from netmon24 fetches measurements and states from one or more PRTG servers, stores them for a year and shows them in 13 ready-made Grafana dashboards. Customers and colleagues build their own views from them without programming. PRTG is read only. The language is chosen per customer: German or English, for Grafana and all dashboards.

## Guides
- [[Deployment]]: Step by step onto a server (Docker or Portainer), update, back up
- [[Operator-Handbook]]: Ongoing operation: customers, certificates, troubleshooting, limits
- [[Tag-Guide]]: Build your own views with PRTG tags
- [[Data-Flow]]: What the collector does: from PRTG to InfluxDB
