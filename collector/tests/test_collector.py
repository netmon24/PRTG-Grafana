import asyncio
from datetime import UTC, datetime

from prtg_collector import collector as col
from prtg_collector.collector import run_all
from prtg_collector.config import AppConfig, CoreConfig, CustomerConfig, Filters
from prtg_collector.dns import DnsCache
from prtg_collector.models import Channel, Device, Inventory, Sensor, Status
from prtg_collector.prtg_client import PrtgError

NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
ENV = {"KA": "a", "KB": "b"}


class FakeWriter:
    def __init__(self, buckets=("musterfirma", "beispiel")):
        self.buckets, self.written = set(buckets), []

    def bucket_exists(self, customer: str) -> bool:
        return customer in self.buckets

    def write(self, customer, points):
        self.written.append((customer, [p.to_line_protocol() for p in points]))

    def lines(self, customer=None):
        return [ln for c, ls in self.written if customer in (None, c) for ln in ls]


class FakeClient:
    def __init__(self, inv=None, error=None, channels=(), channel_error=None):
        self.inv, self.error, self.closed = inv, error, False
        self.channels, self.channel_error = list(channels), channel_error

    async def fetch_channels(self):
        if self.channel_error:
            raise self.channel_error
        return self.channels

    async def fetch_inventory(self):
        if self.error:
            raise self.error
        return self.inv

    async def aclose(self):
        self.closed = True


def _inv(n=2):
    dev = Device(1, "srv-01", "10.0.0.1", "P", "G", ("web",))
    return Inventory(
        [dev], [Sensor(10 + i, 1, f"S{i}", "Ping", Status.UP, tags=("web",)) for i in range(n)]
    )


def _cfg(filters=None):
    core = lambda cid, env: CoreConfig(
        id=cid, url="https://x.example.invalid:1616", api_key_env=env, filters=filters or Filters()
    )
    return AppConfig(
        customers=[
            CustomerConfig(id="musterfirma", cores=[core("core-a", "KA")]),
            CustomerConfig(id="beispiel", cores=[core("core-b", "KB")]),
        ]
    )


def _dns():
    return DnsCache(
        reverse=lambda ip: ("srv-01.example.invalid", [], [ip]), forward=lambda n: "10.0.0.1"
    )


async def test_core_failure_does_not_stop_other_cores():
    clients = {
        "core-a": FakeClient(error=PrtgError("core-a", 401, "API-Key abgelehnt (401).")),
        "core-b": FakeClient(inv=_inv()),
    }
    w = FakeWriter()
    results = await run_all(_cfg(), ENV, lambda core, token: clients[core.id], w, _dns(), NOW)
    assert results[("musterfirma", "core-a")].errors == 1
    assert results[("beispiel", "core-b")].errors == 0
    assert any("prtg_sensor_status" in ln for ln in w.lines("beispiel"))
    failed = [ln for ln in w.lines("musterfirma") if ln.startswith("collector_run")]
    assert len(failed) == 1 and "errors=1i" in failed[0] and "API-Key abgelehnt" in failed[0]
    assert all(c.closed for c in clients.values())


async def test_run_writes_collector_run_point_with_counts():
    w = FakeWriter()
    await run_all(_cfg(), ENV, lambda core, token: FakeClient(inv=_inv(2)), w, _dns(), NOW)
    [run] = [ln for ln in w.lines("beispiel") if ln.startswith("collector_run")]
    assert "objects_read=2i" in run and "errors=0i" in run and "schema_version=1i" in run
    assert "core=core-b" in run and "duration_ms=" in run


async def test_dns_name_ends_up_in_points():
    w = FakeWriter()
    await run_all(_cfg(), ENV, lambda core, token: FakeClient(inv=_inv(1)), w, _dns(), NOW)
    assert any("dns_name=srv-01.example.invalid" in ln for ln in w.lines("beispiel"))


async def test_filter_applied_before_writing():
    w = FakeWriter()
    cfg = _cfg(Filters(tags=["gibt-es-nicht"]))
    await run_all(cfg, ENV, lambda core, token: FakeClient(inv=_inv()), w, _dns(), NOW)
    assert not any("prtg_sensor_status" in ln for ln in w.lines())


async def test_empty_inventory_writes_only_collector_run():
    w = FakeWriter()
    await run_all(_cfg(), ENV, lambda core, token: FakeClient(inv=Inventory()), w, _dns(), NOW)
    assert {ln.split(",")[0] for ln in w.lines()} == {"collector_run"}


async def test_unexpected_error_is_counted_not_raised():
    w = FakeWriter()
    clients = {
        "core-a": FakeClient(error=RuntimeError("kaputt geheimwert")),
        "core-b": FakeClient(inv=_inv()),
    }
    results = await run_all(_cfg(), ENV, lambda core, token: clients[core.id], w, _dns(), NOW)
    assert results[("musterfirma", "core-a")].errors == 1
    assert "geheimwert" not in "".join(w.lines())  # nur Fehlertyp, nie Inhalt


async def test_write_failure_names_the_cause_with_http_status():  # Befund 5
    class StatusError(Exception):
        status = 404

    class BrokenWriter(FakeWriter):
        def write(self, customer, points):
            raise StatusError("bucket not found")

    clients = {"core-a": FakeClient(inv=_inv()), "core-b": FakeClient(inv=_inv())}
    results = await run_all(
        _cfg(), ENV, lambda core, token: clients[core.id], BrokenWriter(), _dns(), NOW
    )
    err = results[("musterfirma", "core-a")]
    assert err.errors == 1 and "HTTP 404" in err.last_error and "Einrichtung" in err.last_error


async def test_channel_values_are_written():
    w = FakeWriter()
    chans = [Channel(10, 0, "Health", "%", 100.0), Channel(10, 1, "Text", "", None)]
    clients = {"core-a": FakeClient(inv=_inv(1), channels=chans), "core-b": FakeClient(inv=_inv(1))}
    await run_all(_cfg(), ENV, lambda core, token: clients[core.id], w, _dns(), NOW)
    lines = [ln for ln in w.lines("musterfirma") if ln.startswith("prtg_channel")]
    assert len(lines) == 1 and "channel=Health" in lines[0] and "value=100" in lines[0]


async def test_channel_failure_keeps_status_data_and_reports_error():
    w = FakeWriter()
    err = PrtgError("core-a", 404, "Pfad nicht gefunden (404).")
    clients = {
        "core-a": FakeClient(inv=_inv(2), channel_error=err),
        "core-b": FakeClient(inv=_inv(1)),
    }
    res = await run_all(_cfg(), ENV, lambda core, token: clients[core.id], w, _dns(), NOW)
    lines = w.lines("musterfirma")
    assert any(ln.startswith("prtg_sensor_status") for ln in lines)
    result = res[("musterfirma", "core-a")]
    assert result.errors == 1 and "Kanalwerte" in (result.last_error or "")


async def test_run_core_has_overall_time_limit():  # Fehlerrunde F22
    import asyncio

    from prtg_collector.collector import run_core

    class Hanging(FakeClient):
        async def fetch_inventory(self):
            await asyncio.sleep(30)  # tröpfelnde Antwort: der Lese-Timeout je Chunk greift nie

    writer = FakeWriter()
    core = CoreConfig(id="core-a", url="https://x.example.invalid:1616", api_key_env="KA")
    res = await asyncio.wait_for(
        run_core("musterfirma", core, Hanging(), writer, DnsCache(), NOW, time_limit_s=0.1), 5
    )
    assert res.errors == 1 and "abgebrochen" in (res.last_error or "")
    assert any("collector_run" in ln and "errors=1" in ln for ln in writer.lines())


async def test_slow_dns_does_not_delay_other_cores_writes():  # Fehlerrunde F06
    import asyncio
    import time

    from prtg_collector.collector import run_core

    def slow(ip):
        time.sleep(0.3)
        raise OSError

    def fast(ip):
        raise OSError

    dev = [Device(i, f"d{i}", f"10.0.{i // 250}.{i % 250 + 1}", "P", "G") for i in range(1, 121)]
    big = Inventory(dev, [Sensor(1000 + d.id, d.id, "Ping", "Ping", Status.UP) for d in dev])
    done: dict[str, float] = {}

    class TimedWriter(FakeWriter):
        def write(self, customer, points):
            done[customer] = time.monotonic() - t0
            super().write(customer, points)

    writer = TimedWriter()
    core = CoreConfig(id="core-a", url="https://x.example.invalid:1616", api_key_env="KA")
    t0 = time.monotonic()
    await asyncio.gather(
        run_core("grossfirma", core, FakeClient(big), writer, DnsCache(reverse=slow), NOW),
        run_core("klein", core, FakeClient(_inv()), writer, DnsCache(reverse=fast), NOW),
    )
    assert done["klein"] < 1.0  # vorher wartete das Schreiben hinter allen DNS-Aufgaben


async def test_empty_answer_is_no_error_but_leaves_a_hint():  # F20
    w = FakeWriter()
    results = await run_all(
        _cfg(), ENV, lambda core, token: FakeClient(inv=Inventory()), w, _dns(), NOW
    )
    res = results[("musterfirma", "core-a")]
    assert res.errors == 0 and "keine Geräte" in res.last_error


async def test_influx_outage_is_reported_as_unreachable_not_as_bad_token():  # F21
    class DownWriter(FakeWriter):
        def write(self, customer, points):
            raise ConnectionError("refused")

    clients = {"core-a": FakeClient(inv=_inv()), "core-b": FakeClient(inv=_inv())}
    results = await run_all(
        _cfg(), ENV, lambda core, token: clients[core.id], DownWriter(), _dns(), NOW
    )
    msg = results[("musterfirma", "core-a")].last_error
    assert "nicht erreichbar" in msg and "Schreib-Token" not in msg


async def test_hanging_dns_lookup_is_cut_off_per_host(monkeypatch):  # F06
    import time

    from prtg_collector import collector as col

    monkeypatch.setattr(col, "DNS_TIMEOUT_S", 0.1)
    dev = Device(1, "srv", "10.0.0.1", "P", "G")
    inv = Inventory([dev], [Sensor(10, 1, "S", "Ping", Status.UP)])
    started = time.monotonic()
    names = await col._resolve_dns(inv, DnsCache(reverse=lambda ip: time.sleep(1.0)))
    assert names == {1: ""} and time.monotonic() - started < 0.8


# --- Fehlermeldungen bei Schreibfehlern (Plan 2026-11-25) ---


class FakeApiError(Exception):
    def __init__(self, status, body=None):
        super().__init__(f"HTTP {status}")
        self.status, self.body = status, body


async def _write_fail(status, body=None):
    class FailWriter(FakeWriter):
        def write(self, customer, points):
            raise FakeApiError(status, body)

    clients = {"core-a": FakeClient(inv=_inv()), "core-b": FakeClient(inv=_inv())}
    results = await run_all(
        _cfg(), ENV, lambda core, token: clients[core.id], FailWriter(), _dns(), NOW
    )
    return results[("musterfirma", "core-a")].last_error


async def test_write_500_points_to_the_database_not_the_token():
    msg = await _write_fail(500)
    assert "HTTP 500" in msg and "Datenträger" in msg and "von selbst" in msg
    assert "Schreib-Token" not in msg


async def test_write_401_and_404_keep_token_and_bucket_advice():
    for status in (401, 403):
        msg = await _write_fail(status)
        assert f"HTTP {status}" in msg and "Schreib-Token" in msg
    msg = await _write_fail(404)
    assert "Bucket" in msg and "Datenträger" not in msg


async def test_write_400_and_unknown_status_get_a_neutral_message():
    for status in (400, 413, 422):
        msg = await _write_fail(status)
        assert "nimmt die Daten nicht an" in msg and "Protokoll der InfluxDB" in msg
    for status in (302, 418):
        msg = await _write_fail(status)
        assert f"HTTP {status}" in msg
        assert "Schreib-Token" not in msg and "Datenträger" not in msg
    assert "Datenträger" in await _write_fail(429)


async def test_write_error_without_status_is_unreachable():
    for status in (None, 0):
        msg = await _write_fail(status)
        assert "nicht erreichbar" in msg and "Schreib-Token" not in msg


async def test_write_error_body_is_logged_short_and_not_in_last_error(caplog):
    caplog.set_level("ERROR", logger="prtg_collector")
    body = b'{"message":"no space left\non device"}' + b"x" * 500
    msg = await _write_fail(500, body)
    assert "no space left" not in msg
    lines = [r.getMessage() for r in caplog.records if "Antwort von InfluxDB" in r.getMessage()]
    assert lines and "no space left on device" in lines[0]
    excerpt = lines[0].split("Antwort von InfluxDB: ", 1)[1]
    assert len(excerpt) <= 200 and "\n" not in lines[0]
    for odd in (None, b"\xff\xfe", ""):
        assert "HTTP 500" in await _write_fail(500, odd)


# --- Ursache fehlerhafter Läufe im Protokoll (Plan 2026-11-25) ---


async def _serve_once(clients, writer=None, env=ENV):
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(0.3, stop.set)
    await col.serve(
        _cfg(), env, lambda core, token: clients[core.id], writer or FakeWriter(), _dns(), stop
    )


async def test_failed_run_logs_the_cause_as_warning(caplog):
    caplog.set_level("INFO", logger="prtg_collector")
    clients = {
        "core-a": FakeClient(error=PrtgError("core-a", 401, "API-Key abgelehnt (401).")),
        "core-b": FakeClient(inv=_inv()),
    }
    await _serve_once(clients)
    warn = [r for r in caplog.records if r.levelname == "WARNING"]
    assert any(
        "core-a" in r.getMessage()
        and "1 Fehler" in r.getMessage()
        and "API-Key abgelehnt" in r.getMessage()
        for r in warn
    )


async def test_clean_run_still_logs_plain_info_line(caplog):
    caplog.set_level("INFO", logger="prtg_collector")
    await _serve_once({"core-a": FakeClient(inv=_inv()), "core-b": FakeClient(inv=_inv())})
    lines = [r for r in caplog.records if r.getMessage().startswith("musterfirma/core-a:")]
    assert len(lines) == 1 and lines[0].levelname == "INFO"
    assert lines[0].getMessage().endswith("Punkte, 0 Fehler")
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


async def test_failed_run_log_never_contains_key_or_token(caplog):
    caplog.set_level("DEBUG", logger="prtg_collector")

    class FailWriter(FakeWriter):
        def write(self, customer, points):
            raise FakeApiError(500, b"x")

    env = {"KA": "geheimer-key-a", "KB": "geheimer-key-b"}
    await _serve_once(
        {"core-a": FakeClient(inv=_inv()), "core-b": FakeClient(inv=_inv())}, FailWriter(), env
    )
    assert "geheimer-key" not in caplog.text and "1 Fehler" in caplog.text


def test_log_run_survives_missing_last_error(caplog):
    caplog.set_level("INFO", logger="prtg_collector")
    col.log_run("k", "c", col.RunResult(points_written=0, errors=1, last_error=None))
    assert any(r.levelname == "WARNING" and "1 Fehler" in r.getMessage() for r in caplog.records)


async def _result(client):
    w = FakeWriter()
    clients = {"core-a": client, "core-b": FakeClient(inv=_inv())}
    results = await run_all(_cfg(), ENV, lambda core, token: clients[core.id], w, _dns(), NOW)
    return results[("musterfirma", "core-a")], w


async def test_run_result_carries_error_code_and_raw_text():
    cases = [
        (
            FakeClient(error=PrtgError("c", 401, "API-Key abgelehnt (401).", "auth")),
            col.E_PRTG_AUTH,
        ),
        (
            FakeClient(error=PrtgError("c", None, "Zertifikat nicht vertrauenswürdig.", "tls")),
            col.E_PRTG_TLS,
        ),
        (
            FakeClient(
                error=PrtgError("c", 500, "PRTG meldet einen Serverfehler (500).", "server")
            ),
            col.E_PRTG_SERVER,
        ),
        (
            FakeClient(error=PrtgError("c", None, "Verbindungsfehler (ConnectError).")),
            col.E_PRTG_OTHER,
        ),
        (FakeClient(error=RuntimeError("x")), col.E_UNEXPECTED),
        (FakeClient(inv=_inv(1), channel_error=PrtgError("c", 404, "weg")), col.E_CHANNELS),
        (FakeClient(inv=Inventory()), col.E_NO_OBJECTS),
    ]
    for client, code in cases:
        res, _ = await _result(client)
        assert res.error_code == code, (code, res.error_code, res.last_error)
        assert res.last_error  # Rohtext bleibt für das Protokoll und für unbekannte Codes


async def test_error_code_is_written_to_collector_run_only_on_errors():
    _res, w = await _result(FakeClient(error=PrtgError("c", 401, "abgelehnt", "auth")))
    run = next(ln for ln in w.lines("musterfirma") if ln.startswith("collector_run"))
    assert 'error_code="prtg_auth"' in run
    ok, w2 = await _result(FakeClient(inv=_inv()))
    assert ok.error_code is None
    run = next(ln for ln in w2.lines("musterfirma") if ln.startswith("collector_run"))
    assert "error_code" not in run


async def test_write_failure_and_timeout_have_codes():
    class Broken(FakeWriter):
        def write(self, customer, points):
            raise ConnectionError("weg")

    clients = {"core-a": FakeClient(inv=_inv()), "core-b": FakeClient(inv=_inv())}
    results = await run_all(_cfg(), ENV, lambda c, t: clients[c.id], Broken(), _dns(), NOW)
    assert results[("musterfirma", "core-a")].error_code == col.E_WRITE_FAILED

    class Slow(FakeClient):
        async def fetch_inventory(self):
            await asyncio.sleep(5)

    w = FakeWriter()
    res = await col.run_core(
        "musterfirma", _cfg().customers[0].cores[0], Slow(), w, _dns(), NOW, time_limit_s=0.05
    )
    assert res.error_code == col.E_TIMEOUT
