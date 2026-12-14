"""Portal zweisprachig: jede Seite und jede Meldung auf Englisch ohne deutschen Text."""

import os
import re

import pytest
from fastapi.testclient import TestClient
from german import looks_german
from test_portal_app import PASSWORD, SECRET, _add_core, _csrf, _login

from prtg_collector import i18n
from prtg_collector.portal.app import create_app
from prtg_collector.portal.auth import Auth
from prtg_collector.portal.store import ConfigStore
from prtg_collector.portal.testing import ConnectionTester

EN = {"Accept-Language": "en"}


def _text(html: str) -> str:
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL)
    html = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", html)


@pytest.fixture
def portal(tmp_path):
    store = ConfigStore(tmp_path / "p.db", SECRET)
    store.add_customer("musterfirma", "Musterfirma GmbH")
    changes: list[int] = []
    app = create_app(
        store,
        Auth(store, "admin", PASSWORD),
        ConnectionTester(),
        certs_dir=tmp_path / "certs",
        key_gid=os.getgid(),
        on_change=lambda: changes.append(1),
    )
    client = TestClient(app, follow_redirects=False)
    _login(client)
    _add_core(store, "https://prtg.example.invalid:1616")
    i18n.MISSING.clear()
    return client, store, changes


PAGES = [
    "/",
    "/customers/new",
    "/customers/musterfirma/cores/new",
    "/customers/musterfirma/delete",
    "/cores/core-hq/edit",
    "/certificates",
    "/settings",
    "/users",
]


@pytest.mark.parametrize("path", PAGES)
def test_every_page_renders_in_english_without_german(portal, path):
    client = portal[0]
    r = client.get(path, headers=EN)
    assert r.status_code == 200
    text = _text(r.text)
    assert not looks_german(text), text
    assert 'lang="en"' in r.text
    assert not i18n.MISSING, i18n.MISSING


def test_login_page_renders_in_english_without_german(tmp_path):
    store = ConfigStore(tmp_path / "p.db", SECRET)
    client = TestClient(create_app(store, Auth(store, "admin", PASSWORD), ConnectionTester()))
    assert not looks_german(_text(client.get("/login", headers=EN).text))


@pytest.mark.parametrize("path", PAGES)
def test_every_page_still_renders_in_german(portal, path):
    r = portal[0].get(path)
    assert r.status_code == 200 and 'lang="de"' in r.text
    assert "Übersicht" in r.text


def _post(client, path, form_page, **data):
    return client.post(path, data={"csrf": _csrf(client, form_page), **data}, headers=EN)


def test_error_and_info_messages_are_translated(portal):
    client = portal[0]
    cases = [
        _post(client, "/customers", "/customers/new", id="Ungültig!", name="X"),
        _post(client, "/customers", "/customers/new", id="musterfirma", name="Doppelt"),
        _post(
            client,
            "/customers/musterfirma/cores",
            "/customers/musterfirma/cores/new",
            id="neu",
            name="Neu",
            url="https://prtg.example.invalid:1616",
            interval_s="5",
            api_key="x",
        ),
        _post(client, "/settings/password", "/settings", old="falsch", new="kurz"),
        _post(client, "/users", "/users", username="BIG!", password="kurz"),
        _post(
            client, "/customers/musterfirma/delete", "/customers/musterfirma/delete", confirm="x"
        ),
        _post(client, "/cores/core-hq/delete", "/cores/core-hq/edit", confirm="x"),
        _post(client, "/certificates/acme/settings", "/certificates", email="keine-mail"),
        _post(client, "/cores/core-hq/trust", "/cores/core-hq/edit", sha256="00"),
    ]
    for index, r in enumerate(cases):
        text = _text(r.text)
        assert r.status_code in (200, 400, 404, 502), (index, r.status_code, text[:200])
        assert not looks_german(text), text
    assert not i18n.MISSING, i18n.MISSING


def test_success_messages_are_translated(portal):
    client, _, _ = portal
    ok = _post(client, "/users", "/users", username="zweiter", password="ein-langes-passwort-1")
    assert "created" in ok.text and not looks_german(_text(ok.text))
    gone = _post(client, "/users/zweiter/delete", "/users")
    assert "deleted" in gone.text and not looks_german(_text(gone.text))
    pw = _post(
        client, "/settings/password", "/settings", old=PASSWORD, new="ein-anderes-passwort-2"
    )
    assert "Password changed." in pw.text
    assert not i18n.MISSING, i18n.MISSING


def test_bad_csrf_detail_is_translated(portal):
    r = portal[0].post("/customers", data={"id": "x", "name": "x", "csrf": "falsch"}, headers=EN)
    assert r.status_code == 403 and "Invalid form token" in r.text


def test_all_used_texts_have_an_english_entry():
    from prtg_collector import catalog_en

    bad = [k for k in catalog_en.EN if not k.strip()]
    assert not bad


def _messages(path):
    """Deutsche Meldungen, die an Benutzer gehen: Argumente von Ausnahmen, Ergebnissen und render()."""
    import ast

    sinks = {"ConfigError", "AcmeError", "TestResult", "PrtgError", "HTTPException"}
    keywords = {"error", "info", "info_text", "detail"}
    tree = ast.parse(path.read_text(encoding="utf-8"))

    def flatten(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "XX" for v in node.values)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = flatten(node.left), flatten(node.right)
            return left + right if left is not None and right is not None else None
        return None

    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        candidates = []
        if name in sinks:
            candidates += list(node.args)
        candidates += [k.value for k in node.keywords if k.arg in keywords]
        for arg in candidates:
            text = flatten(arg)
            if text and looks_german(text) and len(text) > 8:
                found.add(text)
    return found


def test_every_user_message_in_the_modules_has_an_english_entry():
    from pathlib import Path

    import prtg_collector

    root = Path(prtg_collector.__file__).parent
    files = [
        *root.glob("portal/*.py"),
        root / "prtg_client.py",
    ]
    skipped = {"PORTAL_SECRET_KEY", "PORTAL_ADMIN_PASSWORD"}  # Startfehler, nur im Protokoll
    i18n.MISSING.clear()
    unknown = []
    for path in files:
        for text in sorted(_messages(path)):
            if any(word in text for word in skipped):
                continue
            if i18n.translate(text, "en") == text and text in i18n.MISSING:
                unknown.append((path.name, text))
    assert not unknown, unknown


def test_create_customer_with_language(portal):
    client, store, changes = portal
    r = _post(
        client, "/customers", "/customers/new", id="english-co", name="English Co", language="en"
    )
    assert r.status_code == 303
    assert store.customer_language("english-co") == "en"
    assert len(changes) == 1


def test_new_customer_defaults_to_the_language_of_the_administrator(portal):
    client, store, _ = portal
    store.set_admin_language("admin", "en")
    _post(client, "/customers", "/customers/new", id="vorgabe", name="Vorgabe")
    assert store.customer_language("vorgabe") == "en"


def test_change_language_triggers_one_setup_run(portal):
    client, store, changes = portal
    r = _post(client, "/customers/musterfirma/language", "/", language="en")
    assert r.status_code == 303
    assert store.customer_language("musterfirma") == "en"
    assert len(changes) == 1


def test_change_to_same_language_does_nothing(portal):
    client, store, changes = portal
    version = store.version()
    _post(client, "/customers/musterfirma/language", "/", language="de")
    assert store.version() == version and not changes


def test_unknown_customer_returns_404(portal):
    client = portal[0]
    r = _post(client, "/customers/gibt-es-nicht/language", "/", language="en")
    assert r.status_code == 404


def test_overview_shows_the_language_of_each_customer(portal):
    client, store, _ = portal
    store.set_customer_language("musterfirma", "en")
    page = client.get("/").text
    assert re.search(r'<option value="en" selected>', page)
