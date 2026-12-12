"""Misst die Ladezeit der Abfragen von Dashboard 2 gegen eine InfluxDB mit Testdaten.

Nur für Entwicklung und gegen eine Test- oder Demo-InfluxDB (nie gegen Produktion). Das Skript legt einen
Wegwerf-Bucket an, schreibt erfundene Gerätedaten (feste Zufallsfolge, 150 Geräte, 7 Tage, Minutentakt),
führt jede Abfrage von Dashboard 2 dreimal aus und löscht den Bucket wieder.

Aufruf (aus dem Ordner collector/, Werte kommen aus der Umgebung, nichts davon wird ausgegeben):
    INFLUX_URL=... INFLUX_ADMIN_TOKEN=... INFLUX_ORG=... uv run python ../scripts/measure_dashboard2.py
"""

import os
import random
import statistics
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from influxdb_client import InfluxDBClient, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

sys.path.insert(0, str(Path(__file__).parent))
import build_dashboards as bd  # noqa: E402

BUCKET = "prtg_measure_tmp"
DEVICES = 150
DAYS = 7
RUNS = 3


def _lines(now: datetime) -> list[str]:
    rnd = random.Random(7)
    devices = []
    for i in range(DEVICES):
        tags = "|".join(
            rnd.sample(["web", "db", "kunde-a", "kunde-b", "linie1", "wlan"], rnd.randint(1, 3))
        )
        devices.append(
            (f"core-{'abc'[i % 3]}", f"geraet{i:03d}", 1000 + i, f"grp{i % 7}", f"|{tags}|")
        )
    out = []
    base = int(now.timestamp()) // 60 * 60
    for minute in range(DAYS * 1440):
        ts = (base - minute * 60) * 10**9
        for core, name, did, grp, tags in devices:
            r = rnd.random()
            code = 0 if r < 0.95 else 1 if r < 0.975 else 2 if r < 0.99 else 3 if r < 0.995 else 4
            out.append(
                f"prtg_device,customer=demo,core={core},probe=p1,group={grp},device={name},"
                f"device_id={did},host=h{did},dns_name={name}.example.invalid,prtg_tags={tags} "
                f"status_code={code}i,sensor_count=4i,sensors_down=0i,sensors_warning=0i {ts}"
            )
    return out


def _run(url: str, token: str, org: str, flux: str) -> tuple[float, int]:
    start = time.perf_counter()
    r = httpx.post(
        f"{url}/api/v2/query",
        params={"org": org},
        headers={"Authorization": f"Token {token}", "Accept": "application/csv"},
        json={"query": flux, "type": "flux"},
        timeout=300,
    )
    r.raise_for_status()
    elapsed = time.perf_counter() - start
    rows = [ln for ln in r.text.splitlines() if ln and not ln.startswith("#")]
    if any(ln.startswith(",error") for ln in rows):  # InfluxDB meldet Abfragefehler mit Status 200
        sys.exit(f"Abfragefehler: {rows[1][:200]}")
    return elapsed, max(len(rows) - 1, 0)


def _queries() -> dict[str, str]:
    return {
        "Verfügbarkeit 24 Stunden": bd.availability_overall("-24h", hourly=False),
        "Verfügbarkeit 7 Tage": bd.availability_overall("-7d", hourly=False),
        "Zehn schlechteste (24 Stunden)": bd.worst_availability("-24h"),
        "Je Gerät 24 Stunden": bd.availability_by_device("-24h", hourly=False),
        "Je Gerät 7 Tage": bd.availability_by_device("-7d", hourly=False),
    }


def main() -> None:
    url, token, org = (
        os.environ["INFLUX_URL"],
        os.environ["INFLUX_ADMIN_TOKEN"],
        os.environ["INFLUX_ORG"],
    )
    client = InfluxDBClient(url=url, token=token, org=org, timeout=600_000)
    buckets = client.buckets_api()
    org_id = client.organizations_api().find_organizations(org=org)[0].id
    if buckets.find_bucket_by_name(BUCKET):
        sys.exit(f"Bucket {BUCKET} existiert schon, bitte nicht überschreiben.")
    bucket = buckets.create_bucket(bucket_name=BUCKET, org_id=org_id)
    try:
        lines = _lines(datetime.now(UTC))
        write = client.write_api(write_options=SYNCHRONOUS)
        for i in range(0, len(lines), 50_000):
            write.write(
                bucket=BUCKET, record=lines[i : i + 50_000], write_precision=WritePrecision.NS
            )
        print(f"{len(lines)} Punkte geschrieben ({DEVICES} Geräte, {DAYS} Tage)")
        for name, query in _queries().items():
            for var in (
                "core",
                "group",
                "device",
            ):  # „Alle“ wie im Dashboard, nicht die Prüfwerte von render_flux
                query = query.replace("${%s:regex}" % var, ".*")
            flux = bd.render_flux(query, BUCKET)
            results = [_run(url, token, org, flux) for _ in range(RUNS)]
            times = [t for t, _ in results]
            print(
                f"{name:34s} min {min(times):5.1f} s  Median {statistics.median(times):5.1f} s"
                f"  Zeilen {results[0][1]}"
            )
    finally:
        buckets.delete_bucket(bucket)
        client.close()


if __name__ == "__main__":
    main()
