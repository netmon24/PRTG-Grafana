# Checkmk-Spike: Bericht (lesend, 11.12.2026)

Kennzeichnung: **[Arne]** = entschieden, **[Annahme]** = Wahl von Claude, **[ungeprüft]** = nicht belegt. Werkzeug: `scripts/spike_checkmk.py`. Die maskierten Rohantworten liegen nur im Arbeitsordner der Sitzung, nicht im Repository.

## Prüfumgebung
- Checkmk Cloud Edition **2.4.0p11**, eine Site, 13 Hosts, 161 Services (Zustand zur Messzeit: 120 OK, 11 WARN, 17 CRIT, 13 UNKNOWN; 2 Services quittiert, keine Wartungsfenster).
- Zugang: Automationsbenutzer mit der Rolle **Guest**, Anmeldung per Bearer-Kopfzeile, Zertifikat selbstsigniert (Prüfung abgeschaltet). Alles nur GET, außer einer Metrik-Abfrage per POST (reine Abfrage).

## Ergebnis auf einen Blick
Die REST-API liefert alles, was für Status und Verfügbarkeit nötig ist, mit der Rolle Guest und in je **einem** Aufruf. Zeitreihen sind über einen POST-Aufruf lesbar.

| Frage | Ergebnis |
|---|---|
| Anmeldung mit Leserolle | Geht. Hosts, Services, Wartungsfenster, Event Console und Version sind lesbar |
| Hosts | 13 Einträge in einem Aufruf. Spalten wählbar (`columns=`): `name`, `state`, `acknowledged`, `scheduled_downtime_depth`, `labels`, `tags`, `address`, `alias` |
| Services | 161 Einträge in einem Aufruf. Spalten wählbar: `host_name`, `description`, `state`, `state_type`, `acknowledged`, `scheduled_downtime_depth`, `plugin_output`, `last_state_change`, `last_check`, `perf_data`, `labels`, `tags` |
| Zustandswerte | Zahlen: 0 OK, 1 WARN, 2 CRIT, 3 UNKNOWN (Hosts: 0 UP, 1 DOWN) |
| Zeitstempel | `last_check` und `last_state_change` als Unix-Sekunden |
| Labels und Tags | Host-Labels vorhanden (`cmk/os_name`, `cmk/os_type`, `cmk/device_type`, `cmk/site` und weitere), Service-Labels in der Messung leer, Tags als Schlüssel-Wert-Paare |
| Leistungsdaten | `perf_data` als Text (`name=wert;warn;crit`), bei 106 von 161 Services gefüllt |
| Zeitreihen | `POST /domain-types/metric/actions/get/invoke` (`reduce` ist `min`, `max` oder `average`) liefert 60-Sekunden-Schritte, Werte als Liste. Im Test waren alle Punkte leer: ob echte Werte kommen, ist **[ungeprüft]** |
| Seitenaufteilung | **Keine.** `limit` und `offset` sind unbekannte Felder (HTTP 400). Ein Aufruf liefert alles. Verhalten bei sehr großen Instanzen **[ungeprüft]** |
| Konfiguration (`host_config`) | Mit Guest leer (0). Für die Konfiguration bräuchte der Benutzer mehr Rechte, das brauchen wir nicht |
| Site-Verbindungen | HTTP 401, braucht das Recht „Site management“. Für Multi-Site siehe offene Punkte |
| Livestatus | TCP 6557 ist nicht erreichbar (nicht eingeschaltet). Als Rückfall derzeit nicht nutzbar |

## Folgen für den Entwurf [Annahme]
- Die Anbindung kann ohne Konfigurationsrechte arbeiten. Empfohlene Rolle: Guest.
- Kein Blättern nötig, dafür muss der Abruf bei großen Instanzen in der Größe geprüft werden (Antwortgröße und Zeit).
- Zustand, Quittierung und Wartungsfenster stehen je Service und Host in den Spalten und lassen sich auf das bestehende Datenmodell abbilden. Einzelheiten kommen in den Entwurf des gemeinsamen Datenmodells.

## Offen
1. Echte Werte aus Zeitreihen (anderen Service mit Leistungsdaten wählen).
2. Größe und Zeit bei einer Instanz mit vielen tausend Services.
3. Multi-Site (Spalte `site` und das Recht für die Site-Verbindungen).
4. Wartungsfenster: Die Instanz hat keines, ein aktives Wartungsfenster ist nicht geprüft.
5. Der Benutzer heißt in der Testinstanz versehentlich `prtg_frafana` (Tippfehler). Kennungen lassen sich nicht umbenennen, bei Bedarf neu anlegen.
6. Das Skript hat zwei Fehler gezeigt, die behoben sind: falscher Wert `avg` (richtig `average`, behoben); die Seitenaufteilungs-Abfragen mit `limit` und `offset` erzeugen erwartbar HTTP 400.
