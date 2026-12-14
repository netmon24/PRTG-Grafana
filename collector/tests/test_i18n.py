import pytest
from german import looks_german

from prtg_collector import catalog_en, i18n


@pytest.fixture(autouse=True)
def _clean_missing():
    i18n.MISSING.clear()
    yield
    i18n.MISSING.clear()


def test_german_returns_text_unchanged():
    assert i18n.translate("Kunde anlegen", "de") == "Kunde anlegen"
    assert i18n.translate("Port {port} nicht erreichbar", "de", port=1616) == (
        "Port 1616 nicht erreichbar"
    )


def test_english_uses_catalog_and_formats_values(monkeypatch):
    monkeypatch.setitem(catalog_en.EN, "Port {port} nicht erreichbar", "Port {port} unreachable")
    assert (
        i18n.translate("Port {port} nicht erreichbar", "en", port=1616) == "Port 1616 unreachable"
    )


def test_unknown_english_text_falls_back_to_german_and_is_recorded():
    assert i18n.translate("Ganz neuer Satz", "en") == "Ganz neuer Satz"
    assert "Ganz neuer Satz" in i18n.MISSING


@pytest.mark.parametrize(
    ("chosen", "header", "expected"),
    [
        ("en", "de", "en"),
        (None, "en-US,en;q=0.9,de;q=0.8", "en"),
        (None, "fr,de;q=0.5", "de"),
        (None, None, "de"),
        ("xx", "en", "en"),
        (None, "de;q=0.2,en;q=0.9", "en"),
    ],
)
def test_pick_language(chosen, header, expected):
    assert i18n.pick_language(chosen, header) == expected


def test_english_catalog_has_no_german_text():
    bad = {k: v for k, v in catalog_en.EN.items() if looks_german(v)}
    assert not bad, bad


def test_formatted_german_message_is_translated_through_a_template(monkeypatch):
    monkeypatch.setitem(
        catalog_en.EN, "Prüfstück {host}:{port} fehlt.", "Test item {host}:{port} missing."
    )
    assert i18n.translate("Prüfstück prtg.example.invalid:1616 fehlt.", "en") == (
        "Test item prtg.example.invalid:1616 missing."
    )
    assert not i18n.MISSING


def test_nested_known_text_inside_a_template_is_translated(monkeypatch):
    monkeypatch.setitem(catalog_en.EN, "Hallo {message} und tschüss", "Hello {message} and bye")
    monkeypatch.setitem(catalog_en.EN, "Welt", "world")
    assert i18n.translate("Hallo Welt und tschüss", "en") == "Hello world and bye"


def test_every_collector_message_has_an_english_translation():
    from prtg_collector.collector import write_error_message

    samples = [
        "Kanalwerte nicht lesbar: Pfad nicht gefunden (404). Läuft die API v2 auf diesem Port (üblich 1616)?",
        "PRTG lieferte keine Geräte und Sensoren (Lizenz und Rechte prüfen).",
        "3 Datenpunkte ohne bekanntes Gerät verworfen.",
        "2 Objekte mit unbrauchbaren Angaben übersprungen.",
        "Abruf nach 180 s abgebrochen (Core antwortet zu langsam).",
        "Unerwarteter Fehler (RuntimeError).",
        *(
            write_error_message(status, "ConnectError")
            for status in (None, 401, 404, 400, 500, 418)
        ),
    ]
    i18n.MISSING.clear()
    for text in samples:
        assert not looks_german(i18n.translate(text, "en")), text
    assert not i18n.MISSING


def test_setup_problem_line_is_translated_and_not_garbled_by_a_shorter_pattern():
    text = "Kunde demo: ConfigError: Kunde x gibt es nicht."
    out = i18n.translate(text, "en")
    assert not looks_german(out) and out.startswith("Customer demo:"), out
    assert "Kunde" not in out


def test_captured_values_are_not_translated():
    assert (
        i18n.translate("Kunde unbekannt gibt es nicht.", "en")
        == "Customer unbekannt does not exist."
    )
