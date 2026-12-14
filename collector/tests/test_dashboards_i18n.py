import pytest
from i18n_dashboards import MISSING, T, current_language, set_language


@pytest.fixture(autouse=True)
def _german_again():
    yield
    set_language("de")
    MISSING.clear()


def test_german_returns_the_text_itself():
    set_language("de")
    assert T("Gesamtübersicht") == "Gesamtübersicht"
    assert not MISSING


def test_english_uses_the_catalog_and_records_missing_texts(monkeypatch):
    import catalog_dashboards_en

    monkeypatch.setitem(catalog_dashboards_en.EN, "Gesamtübersicht", "Overview")
    set_language("en")
    assert T("Gesamtübersicht") == "Overview"
    assert T("Unbekannter Satz") == "Unbekannter Satz"
    assert MISSING == {"Unbekannter Satz"}


def test_unknown_language_is_rejected_and_current_language_is_reported():
    with pytest.raises(ValueError):
        set_language("fr")
    set_language("en")
    assert current_language() == "en"


# --- Dashboards 1 bis 13 auf Englisch ---

import json
import re
from pathlib import Path

import build_dashboards
from german import looks_german

# PRTG-Kanalnamen bleiben in der Sprache von PRTG (Entscheidung 14.12.2026, nicht übersetzt).
_PRTG_CHANNEL_NAMES = re.compile(
    r"(Intervallverzögerung|Tage bis zum Ablauf|Selbstsigniert|Widerrufen|Speichernutzung|"
    r"Freier Datenspeicher|Prozessorlast|Warteschlange|Zustand|Gesundheit)"
)


def _strings(node, key=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield "key", k
            yield from _strings(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v, key)
    elif isinstance(node, str):
        yield key, node


def _english(tmp_path):
    build_dashboards.build_all(tmp_path, "en")
    return {
        p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(tmp_path.glob("*.json"))
    }


def test_english_dashboards_have_no_german_text(tmp_path):
    found = []
    for name, dash in _english(tmp_path).items():
        assert len(dash["panels"]) >= 3, name
        for key, text in _strings(dash):
            if re.fullmatch(r"[a-z_]+", text) or key == "key":
                continue  # technische Namen (Spalten, Felder), keine Anzeige
            if key == "query":
                # Flux: nur Anführungszeichen-Inhalte prüfen, PRTG-Kanalnamen ausnehmen
                for literal in re.findall(r'"([^"\n]*)"', text):
                    if re.fullmatch(r"[a-z_]+", literal):
                        continue  # technischer Spaltenname
                    if looks_german(literal) and not _PRTG_CHANNEL_NAMES.search(literal):
                        found.append((name, "query", literal))
            elif key not in ("uid", "url", "pattern") and looks_german(text):
                found.append((name, key, text[:80]))
    assert not found, found


def test_english_time_format_and_status_words(tmp_path):
    text = " ".join(json.dumps(d, ensure_ascii=False) for d in _english(tmp_path).values())
    assert "time: YYYY-MM-DD HH:mm:ss" in text and "DD.MM.YYYY" not in text
    for word in ('"Down"', '"Warning"', '"Paused"', '"Unknown"'):
        assert word in text, word


def test_german_files_do_not_change_when_english_is_built(tmp_path):
    build_dashboards.build_all(tmp_path / "en", "en")
    build_dashboards.build_all(tmp_path / "de", "de")
    committed = Path(__file__).resolve().parents[2] / "grafana" / "dashboards" / "de"
    for path in (tmp_path / "de").glob("*.json"):
        assert path.read_text(encoding="utf-8") == (committed / path.name).read_text(
            encoding="utf-8"
        )


def test_english_certificate_yes_no_labels(tmp_path):
    dash = _english(tmp_path)["11-zertifikate.json"]
    texts = {t for key, t in _strings(dash) if key == "text"}
    assert {"No", "Yes", "unknown"} <= texts


def test_prtg_channel_names_in_queries_are_not_translated(tmp_path):
    dash = _english(tmp_path)["06-probe-health.json"]
    queries = " ".join(t for key, t in _strings(dash) if key == "query")
    assert "WMI Intervallverzögerung" in queries and "Prozessorlast Probe-Prozess" in queries
    cert = " ".join(
        t for key, t in _strings(_english(tmp_path)["11-zertifikate.json"]) if key == "query"
    )
    assert "Tage bis zum Ablauf" in cert


def test_every_catalog_entry_is_used(tmp_path):
    import catalog_dashboards_en

    german = " ".join(
        p.read_text(encoding="utf-8")
        for p in (Path(__file__).resolve().parents[2] / "grafana" / "dashboards" / "de").glob(
            "*.json"
        )
    )
    unused = []
    for key in catalog_dashboards_en.EN:
        needle = json.dumps(key, ensure_ascii=False)[1:-1]
        if needle not in german:
            unused.append(key)
    assert not unused, unused


def test_channel_and_field_filters_are_identical_in_both_languages(tmp_path):
    """Filter auf PRTG-Kanalnamen und Felder dürfen nie übersetzt werden (sonst bleiben Panels leer)."""
    pattern = re.compile(
        r'r\.(?:channel|_field|sensor_type|_measurement)\s*(?:==|!=)\s*\\"([^\\]*)\\"'
    )
    german = {}
    for lang in ("de", "en"):
        build_dashboards.build_all(tmp_path / lang, lang)
        german[lang] = {
            p.name: sorted(pattern.findall(p.read_text(encoding="utf-8")))
            for p in (tmp_path / lang).glob("*.json")
        }
    assert german["de"] == german["en"]
    assert any(german["de"].values())
