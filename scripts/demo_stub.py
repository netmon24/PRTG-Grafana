"""Demo-Ersatz für PRTG (nur zum Vorführen ohne Core-Server): liefert erfundene Geräte und Sensoren.
Start: cd collector && DEMO_PROFILE=werk|filialen|cloud DEMO_PORT=<Port> uv run python ../scripts/demo_stub.py
Im Portal als Core-Adresse http://host.docker.internal:<Port> eintragen, Zertifikat: nicht prüfen."""

import os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "collector" / "tests"))
from stub_server import StubServer, channel, device, obj, sensor

PROFILES = {
    # Name: (Probe, Gruppen, Geräte (Id, Name, Gruppe, Tags))
    "werk": ("Demo-Probe", ["Produktion", "Büro", "Rechenzentrum"],
             [(100, "Fertigungslinie 1", 10, ["maschine", "linie1"]), (101, "Fertigungslinie 2", 10, ["maschine", "linie2"]),
              (102, "Abfüllanlage", 10, ["maschine", "linie1"]), (103, "Drucker Empfang", 11, ["drucker"]),
              (104, "Switch Büro", 11, ["netzwerk"]), (105, "Datenbank-Server", 12, ["server", "db"]),
              (106, "Webserver", 12, ["server", "web"]), (107, "Firewall", 12, ["netzwerk", "kritisch"])]),
    "filialen": ("Filial-Probe", ["Filiale Nord", "Filiale Süd", "Zentrale"],
                 [(100, "Kasse Nord 1", 10, ["kasse", "filiale-nord"]), (101, "Kasse Nord 2", 10, ["kasse", "filiale-nord"]),
                  (102, "Router Nord", 10, ["netzwerk", "filiale-nord"]), (103, "Kasse Süd 1", 11, ["kasse", "filiale-sued"]),
                  (104, "Router Süd", 11, ["netzwerk", "filiale-sued"]), (105, "Warenwirtschaft", 12, ["server", "kritisch"]),
                  (106, "Dateiserver", 12, ["server"]), (107, "WLAN-Controller", 12, ["netzwerk"])]),
    "cloud": ("Cloud-Probe", ["Anwendungen", "Datenbanken", "Netzwerk"],
              [(100, "App-Server 1", 10, ["server", "web"]), (101, "App-Server 2", 10, ["server", "web"]),
               (102, "Mail-Gateway", 10, ["server", "mail"]), (103, "SQL-Cluster A", 11, ["server", "db", "kritisch"]),
               (104, "SQL-Cluster B", 11, ["server", "db"]), (105, "Load Balancer", 12, ["netzwerk", "kritisch"]),
               (106, "VPN-Gateway", 12, ["netzwerk"]), (107, "Backup-Server", 11, ["server", "backup"])]),
}
probe_name, group_names, specs = PROFILES[os.environ.get("DEMO_PROFILE", "werk")]
probes = [obj(1, probe_name, parent={"id": "0", "name": "Root", "type": "REFERENCED_ROOT"})]
groups = [obj(10 + i, n, parent={"id": "1", "name": probe_name, "type": "REFERENCED_PROBE"}) for i, n in enumerate(group_names)]
devices = [device(i, n, g, host=f"10.20.0.{i-90}", tags=t) for i, n, g, t in specs]
sensors, sid = [], 1000
import itertools
cycle = itertools.cycle(["UP"] * 9 + ["WARNING"] + ["UP"] * 17 + ["PAUSED_BY_PARENT", "UP"])
for did, name, g, tags in specs:
    for kind in ("Ping", "CPU-Last", "Speicher", "Port 443"):
        sensors.append(sensor(sid, did, f"{kind}", status=next(cycle), kind_name=kind, tags=[kind.lower().split()[0]], parenttags=tags))
        sid += 1
import math, random
random.seed(int(os.environ.get("DEMO_SEED", "7")))
CHANNELS = [("Antwortzeit", "ms"), ("Auslastung", "%")]
chans = [channel(int(sen["id"]), i, n, 0.0, u) for sen in sensors for i, (n, u) in enumerate(CHANNELS)]


def tick(step: int) -> None:
    """Lässt Kanalwerte schwanken und gelegentlich einen Sensor den Status wechseln (für Dashboard 4 und 5)."""
    for c in chans:
        base = 20 + 15 * math.sin(step / 8 + int(c["id"].split(".")[0]) % 7)
        c["last_measurement"]["value"] = round(max(0.0, base + random.uniform(-4, 4)), 2)
    for sen in sensors:  # kurze Ausfälle heilen nach etwa einer Minute, feste Warnungen und Pausen bleiben
        if sen["status"] == "DOWN" and random.random() < 0.4:
            sen["status"] = "UP"
    if random.random() < 0.1:
        sen = random.choice(sensors)
        if sen["status"] == "UP":
            sen["status"] = "DOWN"


with StubServer(probes=probes, groups=groups, devices=devices, sensors=sensors, channels=chans, host="0.0.0.0", port=int(os.environ.get("DEMO_PORT", "0"))) as s:
    print("PORT", s._srv.server_port, flush=True)
    n = 0
    while True:
        tick(n)
        n += 1
        time.sleep(20)
