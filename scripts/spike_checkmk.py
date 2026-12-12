#!/usr/bin/env python3
"""Lesender Spike gegen die Checkmk REST-API 1.0: Wegwerfwerkzeug, kein Produktcode.

Plan: docs/superpowers/plans/2026-11-17-checkmk-spike.md

Aufruf (Zugang nur über Umgebungsvariablen, nie im Chat oder Repo):
    CMK_BASE_URL=https://host/<site> CMK_USER=<automation> CMK_SECRET=... \
        [CMK_VERIFY_SSL=false] python3 scripts/spike_checkmk.py [Ausgabeordner, Standard spike-checkmk-raw]

Nur GET. Einzige Ausnahme ist die Metrik-Abfrage (POST, reine Abfrage), sie steht in POST_ERLAUBT.
Jede andere Methode oder jeder andere POST-Pfad bricht das Skript ab, bevor etwas gesendet wird.
Host-Namen, IP-Adressen, Site-Name, Benutzer und Secret werden vor dem Ablegen ersetzt.
"""

from __future__ import annotations

import json
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

API = "/check_mk/api/1.0"
POST_ERLAUBT = {"/domain-types/metric/actions/get/invoke"}
SERVICE_SPALTEN = [
    "host_name",
    "description",
    "state",
    "state_type",
    "acknowledged",
    "scheduled_downtime_depth",
    "plugin_output",
    "last_state_change",
    "last_check",
    "perf_data",
    "labels",
    "tags",
]
HOST_SPALTEN = [
    "name",
    "state",
    "acknowledged",
    "scheduled_downtime_depth",
    "labels",
    "tags",
    "address",
    "alias",
]
_IPV4 = re.compile(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b")


def _cols(spalten: list[str]) -> str:
    return "&".join(f"columns={s}" for s in spalten)


class Spike:
    def __init__(self, base_url: str, user: str, secret: str, verify_ssl: bool) -> None:
        parsed = urllib.parse.urlparse(base_url)
        self.base = base_url.rstrip("/")
        self.host = parsed.hostname or ""
        self.site = parsed.path.strip("/")
        self.user, self.secret = user, secret
        self.ctx = None if verify_ssl else ssl._create_unverified_context()
        self.antworten: dict[str, tuple[int, str]] = {}
        self.host_namen: dict[str, str] = {}

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, str]:
        route = path.split("?")[0]
        if method == "POST" and route not in POST_ERLAUBT:
            raise SystemExit(f"Abbruch: POST auf {route} ist nicht erlaubt (Spike ist nur lesend).")
        if method not in ("GET", "POST"):
            raise SystemExit(f"Abbruch: Methode {method} ist nicht erlaubt.")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + API + path,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.user} {self.secret}",
                "Accept": "application/json",
                **({"Content-Type": "application/json"} if data else {}),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60, context=self.ctx) as resp:
                code, text = resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            code, text = err.code, err.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError) as err:
            code, text = 0, str(err)
        self.antworten[f"{method} {path}"] = (code, text)
        return code, text

    def json_or_none(self, text: str) -> object:
        try:
            return json.loads(text)
        except ValueError:
            return None

    def mask(self, text: str) -> str:
        for echt, platz in sorted(self.host_namen.items(), key=lambda kv: -len(kv[0])):
            text = text.replace(echt, platz)
        if self.host:
            text = text.replace(self.host, "checkmk.example.invalid")
        if self.site:
            text = re.sub(
                rf"(?<![A-Za-z0-9_]){re.escape(self.site)}(?![A-Za-z0-9_])", "site-1", text
            )
        for geheim, platz in ((self.secret, "<secret>"), (self.user, "<benutzer>")):
            if geheim:
                text = text.replace(geheim, platz)
        seen: dict[str, str] = {}

        def repl(m: re.Match[str]) -> str:
            return seen.setdefault(m.group(0), f"192.0.2.{len(seen) + 1}")

        return _IPV4.sub(repl, text)

    def sammle_host_namen(self) -> None:
        for key, (code, text) in self.antworten.items():
            if code != 200 or "domain-types/host" not in key:
                continue
            data = self.json_or_none(text)
            items = data.get("value") if isinstance(data, dict) else None
            for item in items or []:
                if not isinstance(item, dict):
                    continue
                name = item.get("id") or (item.get("extensions") or {}).get("name")
                if isinstance(name, str) and len(name) > 2 and name not in self.host_namen:
                    self.host_namen[name] = f"host-{len(self.host_namen) + 1:03d}"

    def felder(self, data: object) -> dict[str, object]:
        """Nur Struktur, keine Werte: oberste Schlüssel, Anzahl, Feldnamen des ersten Eintrags."""
        if isinstance(data, dict):
            info: dict[str, object] = {"schluessel": sorted(data)}
            items = data.get("value")
            if isinstance(items, list):
                info["anzahl"] = len(items)
                if items and isinstance(items[0], dict):
                    info["eintrag_schluessel"] = sorted(items[0])
                    ext = items[0].get("extensions")
                    if isinstance(ext, dict):
                        info["extensions_schluessel"] = sorted(ext)
            return info
        if isinstance(data, list):
            return {"anzahl": len(data)}
        return {}


def run(base_url: str, user: str, secret: str, verify_ssl: bool, out_dir: Path) -> dict[str, int]:
    s = Spike(base_url, user, secret, verify_ssl)
    out_dir.mkdir(parents=True, exist_ok=True)

    s.call("GET", "/version")  # Frage 1
    s.call("GET", "/domain-types/host/collections/all")  # Frage 2, ohne Spaltenauswahl
    s.call("GET", f"/domain-types/host/collections/all?{_cols(HOST_SPALTEN)}")  # Fragen 2, 5, 7
    s.call("GET", "/domain-types/service/collections/all")  # Frage 3, ohne Spaltenauswahl
    code, text = s.call(
        "GET", f"/domain-types/service/collections/all?{_cols(SERVICE_SPALTEN)}"
    )  # 3, 5, 7
    s.call(
        "GET", "/domain-types/host_config/collections/all"
    )  # Frage 5: Labels, Tags, Ordner der Konfiguration
    s.call("GET", "/domain-types/downtime/collections/all")  # Frage 7
    s.call("GET", "/domain-types/event_console/collections/all")  # Frage 8
    s.call("GET", "/domain-types/site_connection/collections/all")  # Frage 9

    # Blättern (Frage 4): Antwort mit Limit und Versatz, dazu die Anzahl ohne Begrenzung.
    s.call("GET", "/domain-types/host/collections/all?limit=1")
    s.call("GET", "/domain-types/service/collections/all?limit=1&offset=1")

    s.sammle_host_namen()
    hosts = list(s.host_namen)
    if hosts:
        s.call(
            "GET",
            "/objects/host/" + urllib.parse.quote(hosts[0], safe="") + "/collections/services",
        )

    # Messwerte (Frage 6): erster Service mit perf_data, erste Kennzahl, letzte 4 Stunden.
    daten = s.json_or_none(text) if code == 200 else None
    for item in (daten.get("value") if isinstance(daten, dict) else None) or []:
        ext = item.get("extensions") if isinstance(item, dict) else None
        perf = (ext or {}).get("perf_data")
        if isinstance(perf, str) and "=" in perf:
            ende = datetime.now(UTC)
            s.call(
                "POST",
                "/domain-types/metric/actions/get/invoke",
                {
                    "type": "single_metric",
                    "host_name": ext.get("host_name"),
                    "service_description": ext.get("description"),
                    "metric_id": perf.split("=")[0].strip().strip("'"),
                    "time_range": {
                        "start": (ende - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "end": ende.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                    "reduce": "average",
                },
            )
            break

    # Rückfall Livestatus (Frage 10): nur prüfen, ob der Port antwortet, es wird nichts gesendet.
    livestatus = False
    try:
        with socket.create_connection((s.host, 6557), timeout=3):
            livestatus = True
    except OSError:
        pass

    s.sammle_host_namen()
    status: dict[str, int] = {}
    zusammenfassung: dict[str, object] = {"livestatus_tcp_6557_erreichbar": livestatus}
    for nr, (key, (code, text)) in enumerate(s.antworten.items(), start=1):
        status[key] = code
        name = (
            f"{nr:02d}_" + re.sub(r"[^a-z0-9]+", "_", s.mask(key).lower()).strip("_")[:80] + ".json"
        )
        (out_dir / name).write_text(s.mask(text[:300_000]), encoding="utf-8")
        zusammenfassung[s.mask(key)] = {"status": code, **s.felder(s.json_or_none(text))}
    (out_dir / "zusammenfassung.json").write_text(
        json.dumps(zusammenfassung, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return status


def main() -> int:
    env = os.environ
    base, user, secret = env.get("CMK_BASE_URL"), env.get("CMK_USER"), env.get("CMK_SECRET")
    if not (base and user and secret):
        print(
            "CMK_BASE_URL (mit Site), CMK_USER und CMK_SECRET müssen als Umgebungsvariablen gesetzt sein."
        )
        return 2
    verify = env.get("CMK_VERIFY_SSL", "true").lower() != "false"
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "spike-checkmk-raw")
    for key, code in run(base, user, secret, verify, out).items():
        print(f"{code:>4}  {key}")
    print(f"Maskierte Antworten und zusammenfassung.json in {out}/ (nicht ins Git übernehmen).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
