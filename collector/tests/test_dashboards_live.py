"""Führt alle Dashboard-Abfragen gegen eine echte InfluxDB aus (pytest -m integration)."""

import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import build_dashboards
import httpx
import pytest
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

from prtg_collector.setup_tenants import InfluxHttp
from prtg_collector.writer import bucket_name

pytestmark = pytest.mark.integration
URL, TOKEN, ORG = (
    os.environ.get("INFLUX_URL"),
    os.environ.get("INFLUX_ADMIN_TOKEN"),
    os.environ.get("INFLUX_ORG", "netmon24"),
)


@pytest.fixture
def seeded():
    if not (URL and TOKEN):
        pytest.skip("INFLUX_URL und INFLUX_ADMIN_TOKEN nicht gesetzt")
    customer = "dt" + uuid.uuid4().hex[:8]
    admin = InfluxHttp(URL, TOKEN, ORG)
    admin.ensure_bucket(bucket_name(customer), 1)
    admin.ensure_bucket(bucket_name(customer) + "_1h", 1)
    client = InfluxDBClient(url=URL, token=TOKEN, org=ORG)
    write = client.write_api(write_options=SYNCHRONOUS)
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    def device_series(dev_id, name, codes, tags="|web|"):
        pts = []
        for i, code in enumerate(codes):
            ts = now - timedelta(minutes=len(codes) - i)
            pts.append(
                Point("prtg_device")
                .tag("customer", customer)
                .tag("core", "core-a")
                .tag("group", "G")
                .tag("probe", "P")
                .tag("device", name)
                .tag("device_id", str(dev_id))
                .tag("host", "h")
                .tag("dns_name", f"{name}.example.invalid")
                .tag("prtg_tags", tags)
                .field("status_code", code)
                .field("sensor_count", 2)
                .field("sensors_down", int(code == 2))
                .field("sensors_warning", 0)
                .time(ts, WritePrecision.S)
            )
        write.write(bucket=bucket_name(customer), record=pts)

    def sensor_series(sid, status_codes, tags="|web|"):
        pts = []
        for i, code in enumerate(status_codes):
            ts = now - timedelta(minutes=len(status_codes) - i)
            pts.append(
                Point("prtg_sensor_status")
                .tag("customer", customer)
                .tag("core", "core-a")
                .tag("group", "G")
                .tag("probe", "P")
                .tag("device", "A")
                .tag("device_id", "1")
                .tag("host", "h")
                .tag("dns_name", "nicht auflösbar")
                .tag("prtg_tags", tags)
                .tag("sensor", f"S{sid}")
                .tag("sensor_id", str(sid))
                .tag("sensor_type", "Ping")
                .field("status", "x")
                .field("status_code", code)
                .field("message", "Meldung")
                .time(ts, WritePrecision.S)
            )
        write.write(bucket=bucket_name(customer), record=pts)

    def channel_series(sid, name, unit, values):
        pts = []
        for i, value in enumerate(values):
            ts = now - timedelta(minutes=len(values) - i)
            pts.append(
                Point("prtg_channel")
                .tag("customer", customer)
                .tag("core", "core-a")
                .tag("group", "G")
                .tag("probe", "P")
                .tag("device", "A")
                .tag("device_id", "1")
                .tag("host", "h")
                .tag("dns_name", "nicht auflösbar")
                .tag("prtg_tags", "|web|")
                .tag("sensor", f"S{sid}")
                .tag("sensor_id", str(sid))
                .tag("sensor_type", "Ping")
                .tag("channel", name)
                .tag("channel_id", "0")
                .tag("unit", unit)
                .field("value", value)
                .time(ts, WritePrecision.S)
            )
        write.write(bucket=bucket_name(customer), record=pts)

    channel_series(10, "Antwortzeit", "ms", [10.0, 12.5, 11.0, 30.0, 9.0])
    sensor_series(10, [0] * 8 + [2, 2])
    sensor_series(11, [0] * 9 + [1])
    write.write(
        bucket=bucket_name(customer),
        record=[
            Point("prtg_tag_catalog")
            .tag("customer", customer)
            .tag("core", "core-a")
            .tag("prtg_tag", "web")
            .tag("object_kind", "sensor")
            .field("count", 2)
            .time(now, WritePrecision.S),
            Point("collector_run")
            .tag("customer", customer)
            .tag("core", "core-a")
            .field("duration_ms", 5)
            .field("objects_read", 2)
            .field("points_written", 4)
            .field("errors", 0)
            .field("schema_version", 1)
            .time(now, WritePrecision.S),
        ],
    )
    device_series(1, "A", [0] * 7 + [2, 2] + [3])  # 2 Ausfälle bei 9 gewerteten Abrufen: 77,8 %
    device_series(2, "B", [3] * 10)  # nur pausiert: darf nicht erscheinen
    yield customer, client
    for suffix in ("", "_1h"):
        b = client.buckets_api().find_bucket_by_name(bucket_name(customer) + suffix)
        client.buckets_api().delete_bucket(b)
    client.close()


def _query(flux: str) -> list[dict]:
    r = httpx.post(
        f"{URL}/api/v2/query",
        params={"org": ORG},
        headers={
            "Authorization": f"Token {TOKEN}",
            "Accept": "application/csv",
            "Content-Type": "application/json",
        },
        json={"query": flux, "type": "flux"},
        timeout=30,
    )
    assert r.status_code == 200, r.text[:300]
    rows = [ln for ln in r.text.splitlines() if ln and not ln.startswith("#")]
    assert not any(ln.startswith(",error") for ln in rows), rows[:2]
    return rows


def _records(rows: list[str]) -> list[dict[str, str]]:
    """CSV-Zeilen als Dicts nach Spaltennamen. InfluxDB legt die Spaltenreihenfolge nach map() nicht fest."""
    header = rows[0].split(",")
    return [dict(zip(header, r.split(","), strict=False)) for r in rows[1:] if r.strip(",")]


def test_availability_flux_matches_known_series(seeded):
    customer, _ = seeded
    flux = build_dashboards.render_flux(
        build_dashboards.availability_by_device("-24h", hourly=False),
        bucket_name(customer),
        core="core-a",
    )
    records = _records(_query(flux))
    assert len(records) == 1, records  # Gerät B (nur pausiert) erscheint nicht
    assert records[0]["key"] == "core-a/1"
    assert abs(float(records[0]["-24h"]) - 77.78) < 0.1


def test_overall_and_worst_availability_match_the_known_series(seeded):
    """Gerät A: 2 Ausfälle bei 9 gewerteten Abrufen (77,8 %). Gerät B ist nur pausiert und fehlt."""
    customer, _ = seeded
    bucket = bucket_name(customer)

    def values(query):
        flux = build_dashboards.render_flux(query, bucket, device="A")
        return _records(_query(flux))

    overall = values(build_dashboards.availability_overall("-24h", hourly=False))
    assert len(overall) == 1 and abs(float(overall[0]["_value"]) - 77.78) < 0.1, overall
    worst = values(build_dashboards.worst_availability("-24h"))
    assert len(worst) == 1 and worst[0]["label"] == "A (core-a)", worst
    assert abs(float(worst[0]["_value"]) - 77.78) < 0.1


def test_last_error_disappears_after_a_clean_run(seeded):
    """Befund 4: core-a hatte vor zwei Minuten einen Fehler, der letzte Lauf (Fixture) war sauber.
    core-b hat im letzten Lauf einen Fehler. Nur dessen Text darf erscheinen."""
    customer, client = seeded
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    def run(core, minutes_ago, errors, last_error=None):
        p = (
            Point("collector_run")
            .tag("customer", customer)
            .tag("core", core)
            .field("duration_ms", 5)
            .field("objects_read", 2)
            .field("points_written", 4)
            .field("errors", errors)
            .field("schema_version", 1)
            .time(now - timedelta(minutes=minutes_ago), WritePrecision.S)
        )
        return p.field("last_error", last_error) if last_error else p

    client.write_api(write_options=SYNCHRONOUS).write(
        bucket=bucket_name(customer),
        record=[run("core-a", 2, 1, "alt"), run("core-b", 1, 1, "neu")],
    )

    def shown(core):
        flux = build_dashboards.render_flux(
            build_dashboards.collector_errors(), bucket_name(customer), core=core
        )
        return "\n".join(_query(flux))

    assert "neu" in shown("core-b")
    assert "alt" not in shown("core-a")


def test_last_error_has_a_row_per_core_even_when_every_run_is_clean(seeded):
    """Ohne jeden Fehltext lieferte die Abfrage nichts, und Grafana ließ die Spalte ganz weg."""
    customer, _ = seeded
    flux = build_dashboards.render_flux(
        build_dashboards.collector_errors(), bucket_name(customer), core="core-a"
    )
    rows = _records(_query(flux))
    assert len(rows) == 1, rows
    assert rows[0]["core"] == "core-a" and rows[0]["last_error"] == "–", rows


def test_certificate_details_join_status_in_one_query(seeded, tmp_path):
    """Dashboard 11: Ein Zertifikatssensor mit Restlaufzeit und Status ergibt genau eine Zeile."""
    customer, client = seeded
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    def point(measurement, **fields):
        p = (
            Point(measurement)
            .tag("customer", customer)
            .tag("core", "core-a")
            .tag("group", "G")
            .tag("probe", "P")
            .tag("device", "A")
            .tag("device_id", "1")
            .tag("host", "h")
            .tag("dns_name", "nicht auflösbar")
            .tag("prtg_tags", "|web|")
            .tag("sensor", "Zert")
            .tag("sensor_id", "20")
            .tag("sensor_type", "SSL")
            .time(now, WritePrecision.S)
        )
        for key, value in fields.items():
            p = p.field(key, value)
        return p

    records = [
        point("prtg_sensor_status", status="x", status_code=1, message="m"),
        *[
            point("prtg_channel", value=value)
            .tag("channel", name)
            .tag("channel_id", str(index))
            .tag("unit", "")
            for index, (name, value) in enumerate(
                (("Tage bis zum Ablauf", 45.0), ("Selbstsigniert", 0.0))
            )
        ],
    ]
    client.write_api(write_options=SYNCHRONOUS).write(bucket=bucket_name(customer), record=records)
    dash = (
        json.loads((tmp_path / "11-zertifikate.json").read_text(encoding="utf-8"))
        if build_dashboards.build_all(tmp_path)
        else {}
    )
    panel = next(p for p in dash["panels"] if p["title"] == "Zertifikate im Einzelnen")
    flux = build_dashboards.render_flux(
        panel["targets"][0]["query"],
        bucket_name(customer),
        core="core-a",
        group="G",
        device="A",
        sensor="Zert",
    )
    rows = _records(_query(flux))
    assert len(rows) == 1, rows
    assert rows[0]["sensor"] == "Zert"
    assert float(rows[0]["tage"]) == 45.0 and float(rows[0]["selbst"]) == 0.0
    assert float(rows[0]["status"]) == 1.0


def test_certificate_history_and_unknown_channels(seeded, tmp_path):
    """Dashboard 11: Verlauf liefert Zeilen, und ein fehlender Kanal ergibt -1 (unbekannt)."""
    customer, client = seeded
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    def point(when, sensor, sensor_id, measurement, **fields):
        p = (
            Point(measurement)
            .tag("customer", customer)
            .tag("core", "core-a")
            .tag("group", "G")
            .tag("probe", "P")
            .tag("device", "A")
            .tag("device_id", "1")
            .tag("host", "h")
            .tag("dns_name", "nicht auflösbar")
            .tag("prtg_tags", "|web|")
            .tag("sensor", sensor)
            .tag("sensor_id", sensor_id)
            .tag("sensor_type", "SSL")
            .time(when, WritePrecision.S)
        )
        for key, value in fields.items():
            p = p.field(key, value)
        return p

    records = []
    for hours in (3, 2, 1, 0):
        when = now - timedelta(hours=hours)
        records.append(
            point(when, "Voll", "20", "prtg_channel", value=45.0 - hours)
            .tag("channel", "Tage bis zum Ablauf")
            .tag("channel_id", "0")
            .tag("unit", "")
        )
        records.append(
            point(when, "Knapp", "21", "prtg_channel", value=10.0 - hours)
            .tag("channel", "Tage bis zum Ablauf")
            .tag("channel_id", "0")
            .tag("unit", "")
        )
    for sid, name in (("20", "Voll"), ("21", "Knapp")):
        records.append(point(now, name, sid, "prtg_sensor_status", status="x", status_code=0))
    records.append(
        point(now, "Voll", "20", "prtg_channel", value=0.0)
        .tag("channel", "Selbstsigniert")
        .tag("channel_id", "1")
        .tag("unit", "")
    )
    client.write_api(write_options=SYNCHRONOUS).write(bucket=bucket_name(customer), record=records)
    build_dashboards.build_all(tmp_path)
    dash = json.loads((tmp_path / "11-zertifikate.json").read_text(encoding="utf-8"))

    def run(title, sensor):
        panel = next(p for p in dash["panels"] if p["title"] == title)
        flux = build_dashboards.render_flux(
            panel["targets"][0]["query"],
            bucket_name(customer),
            core="core-a",
            group="G",
            device="A",
            sensor=sensor,
        )
        return _records(_query(flux))

    history = run("Restlaufzeit der zehn kürzesten Zertifikate", "Voll")
    assert {r["reihe"] for r in history} == {"A / Voll"}, history
    voll = run("Zertifikate im Einzelnen", "Voll")
    knapp = run("Zertifikate im Einzelnen", "Knapp")
    assert len(voll) == 1 and float(voll[0]["selbst"]) == 0.0, voll
    assert len(knapp) == 1, knapp
    assert float(knapp[0]["selbst"]) == -1.0, knapp
    assert float(knapp[0]["widerrufen"]) == -1.0, knapp


def test_every_panel_query_is_valid_flux(seeded, tmp_path):
    customer, _ = seeded
    for path in build_dashboards.build_all(tmp_path):
        dash = json.loads(path.read_text(encoding="utf-8"))
        for panel in dash["panels"]:
            for index, t in enumerate(panel.get("targets", [])):
                flux = build_dashboards.render_flux(
                    t["query"], bucket_name(customer), core="core-a", group="G", device="A"
                )
                rows = _query(flux)  # wirft bei Syntax- und Typfehlern
                if panel["title"] in {
                    "Sensoren gesamt",
                    "Offene Probleme",
                    "Datenstand (Alter des letzten Abrufs)",
                    "Collector-Gesundheit je Core",
                    "Verfügbarkeit 24 Stunden",
                    "Aktuelle Werte der gewählten Kanäle",
                    "Kanalwerte im Verlauf",
                    "Ereignisse (Statuswechsel)",
                    "Statuswechsel im Zeitraum",
                }:
                    # Der Fehlertext (zweites Ziel von „Collector-Gesundheit je Core“) bleibt nach
                    # einem sauberen Lauf zu Recht leer, siehe test_last_error_disappears_after_a_clean_run.
                    if panel["title"] == "Collector-Gesundheit je Core" and index > 0:
                        continue
                    assert len(rows) >= 2, f"{panel['title']}: keine Daten trotz gesetzter Reihen"


def test_status_changes_are_derived_with_old_and_new_status(seeded):
    customer, _ = seeded
    flux = build_dashboards.render_flux(
        build_dashboards.status_changes(), bucket_name(customer), core="core-a", group="G"
    )
    rows = _query(flux)
    joined = "\n".join(rows)
    # Sensor 10: OK -> Ausfall (0 -> 2); Sensor 11: OK -> Warnung (0 -> 1)
    assert ",S10," in joined and ",S11," in joined
    header, *body = rows
    cols = header.strip(",").split(",")
    by = [dict(zip(cols, r.strip(",").split(","), strict=False)) for r in body]
    s10 = next(r for r in by if r["sensor"] == "S10")
    assert (s10["von"], s10["neu"]) == ("0", "2")


def test_every_english_panel_query_is_valid_flux(seeded, tmp_path):
    """Die übersetzten Spalten- und Reihennamen dürfen keine Abfrage unbrauchbar machen."""
    customer, _ = seeded
    for path in build_dashboards.build_all(tmp_path, "en"):
        dash = json.loads(path.read_text(encoding="utf-8"))
        for panel in dash["panels"]:
            for t in panel.get("targets", []):
                flux = build_dashboards.render_flux(
                    t["query"], bucket_name(customer), core="core-a", group="G", device="A"
                )
                _query(flux)  # wirft bei Syntax- und Typfehlern


def _error_rows(client, customer, build_language, runs):
    """Schreibt Läufe, fragt Dashboard 1 „Letzter Fehler“ je Core ab und liefert {core: Text}."""
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    def run(core, last_error, code):
        p = (
            Point("collector_run")
            .tag("customer", customer)
            .tag("core", core)
            .field("duration_ms", 5)
            .field("objects_read", 2)
            .field("points_written", 4)
            .field("errors", 1 if last_error else 0)
            .field("schema_version", 1)
            .time(now, WritePrecision.S)
        )
        if last_error:
            p = p.field("last_error", last_error)
        return p.field("error_code", code) if code else p

    client.write_api(write_options=SYNCHRONOUS).write(
        bucket=bucket_name(customer), record=[run(c, e, k) for c, e, k in runs]
    )
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        build_dashboards.build_all(Path(tmp), build_language)
        dash = json.loads((Path(tmp) / "01-gesamtuebersicht.json").read_text(encoding="utf-8"))
    panel = next(
        p
        for p in dash["panels"]
        if p["title"] in ("Collector-Gesundheit je Core", "Collector health per core")
    )
    query = next(t["query"] for t in panel["targets"] if "error_code" in t["query"])
    out = {}
    for core, _, _ in runs:
        flux = build_dashboards.render_flux(query, bucket_name(customer), core=core)
        rows = _records(_query(flux))
        out[core] = rows[0]["last_error"]
    return out


def test_last_error_panel_shows_localized_text_for_known_code(seeded):
    customer, client = seeded
    runs = [
        ("core-a", "API-Key abgelehnt (401).", "prtg_auth"),
        ("core-b", "Rohtext ohne Code", None),
        ("core-c", "Rohtext zu neuem Code", "gibt_es_noch_nicht"),
    ]
    german = _error_rows(client, customer, "de", runs)
    assert german["core-a"].startswith("API-Key abgelehnt oder ohne Leserechte")
    assert german["core-b"] == "Rohtext ohne Code"
    assert german["core-c"] == "Rohtext zu neuem Code"
    english = _error_rows(client, customer, "en", runs)
    assert english["core-a"].startswith("API key rejected or without read rights")
    assert english["core-b"] == "Rohtext ohne Code"  # ohne Code bleibt der Rohtext stehen


def test_old_dns_value_is_still_mapped():
    """Ältere Daten tragen „nicht auflösbar“, neue „unresolved“: beide zeigt Grafana gleich an."""
    import re

    mapping = build_dashboards.dns_mapping()["value"][0]["options"]
    for value in ("unresolved", "nicht auflösbar"):
        assert re.match(mapping["pattern"], value)
    assert not re.match(mapping["pattern"], "srv-01.example.invalid")
