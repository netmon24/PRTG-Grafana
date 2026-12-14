"""Übersetzung der Dashboard-Texte beim Erzeugen. Deutscher Text ist der Schlüssel (wie im Portal)."""

from __future__ import annotations

import re
from typing import Any

from catalog_dashboards_en import EN

LANGUAGES = ("de", "en")
MISSING: set[str] = set()
_language = "de"


def set_language(lang: str) -> None:
    global _language
    if lang not in LANGUAGES:
        raise ValueError(f"Sprache {lang!r} unbekannt, erlaubt: {', '.join(LANGUAGES)}")
    _language = lang


def current_language() -> str:
    return _language


def T(text: str) -> str:  # noqa: N802 - kurzer Name, wird um jeden Text gesetzt
    """Deutsch: der Text selbst. Englisch: Katalogeintrag; fehlt er, bleibt der Text und wird vermerkt."""
    if _language == "de":
        return text
    found = EN.get(text)
    if found is None:
        MISSING.add(text)
        return text
    return found


# Überschrift in der Titelzeile: Großer Titel und erklärender Satz werden einzeln übersetzt.
_HEADING = re.compile(
    r'^(<div style="text-align:center[^"]*"><div style="font-size:38px[^"]*">)(.*?)'
    r'(</div>\n\n<div style="font-size:16px[^"]*">)(.*?)(</div></div>)$',
    re.S,
)
_QUOTED = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


_RECORD_KEY = re.compile(
    r"(?<![\w\"])(" + "|".join(re.escape(k) for k in EN if re.fullmatch(r"\w+", k)) + r"):"
)


def _text(value: str) -> str:
    """Übersetzt eine Zeichenkette, Absatz für Absatz; Unbekanntes bleibt stehen."""
    if value in EN:
        return EN[value]
    heading = _HEADING.match(value)
    if heading:
        a, title, b, sentence, c = heading.groups()
        return a + EN.get(title, title) + b + EN.get(sentence, sentence) + c
    if "\n\n" in value:
        return "\n\n".join(EN.get(p, p) for p in value.split("\n\n"))
    return value


# Filter auf PRTG-Kanalnamen und Felder bleiben, wie sie sind (Kanalnamen stehen in der PRTG-Sprache).
_FILTER_BEFORE = re.compile(r"r\.(?:channel|_field|sensor_type|_measurement)\s*(?:==|!=)\s*$")


def _query(value: str) -> str:
    """Flux: nur ganze Zeichenketten in Anführungszeichen, die im Katalog stehen (Spalten- und Reihennamen)."""
    def literal(m: re.Match[str]) -> str:
        if m.group(1) not in EN or _FILTER_BEFORE.search(value[: m.start()]):
            return m.group(0)
        return f'"{EN[m.group(1)]}"'

    value = _QUOTED.sub(literal, value)
    # Spaltennamen als Feld eines Flux-Datensatzes, ohne Anführungszeichen: `Verfügbarkeit: 100.0`
    return _RECORD_KEY.sub(lambda m: EN[m.group(1)] + ":", value)


def translate_dashboard(node: Any, key: str = "") -> Any:
    """Übersetzt ein erzeugtes Dashboard (deutsch) ins Englische.

    PRTG-Kanalnamen in Abfragen bleiben, wie sie sind: sie stehen nicht im Katalog."""
    if isinstance(node, dict):
        return {EN.get(k, k): translate_dashboard(v, k) for k, v in node.items()}
    if isinstance(node, list):
        return [translate_dashboard(v, key) for v in node]
    if isinstance(node, str):
        return _query(node) if key == "query" else _text(node)
    return node
