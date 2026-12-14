"""Übersetzung mit dem deutschen Text als Schlüssel (wie gettext).

Deutsch gibt den Text unverändert zurück, Englisch sucht ihn in `catalog_en.EN`. Fehlt der Eintrag,
erscheint der deutsche Text (nie ein Absturz) und er wird in `MISSING` vermerkt; ein Test schlägt dann an.
"""

from __future__ import annotations

import re

from . import catalog_en

LANGUAGES = ("de", "en")
DEFAULT = "de"
MISSING: set[str] = set()


_TEMPLATES: tuple[int, int, list[tuple[re.Pattern[str], str]]] | None = None


_FREE_TEXT = ("message", "problem", "line", "error")  # dürfen Doppelpunkte enthalten


def _capture(name: str) -> str:
    """Namen und Zahlen enthalten keinen Doppelpunkt; so greift „Kunde {id} gibt es nicht.“ nicht in
    eine längere Meldung „Kunde x: Fehler: Kunde y gibt es nicht.“."""
    return f"(?P<{name}>.+?)" if name.endswith(_FREE_TEXT) else f"(?P<{name}>[^:]+?)"


def _templates() -> list[tuple[re.Pattern[str], str]]:
    """Katalogeinträge mit {Name}-Platzhaltern als Muster. So lassen sich auch schon formatierte
    deutsche Meldungen (zum Beispiel aus Ausnahmen) übersetzen, ohne dass der Aufrufer die Werte trennt."""
    global _TEMPLATES
    key = (id(catalog_en.EN), len(catalog_en.EN))
    if _TEMPLATES is None or _TEMPLATES[:2] != key:
        compiled = []
        for german, english in catalog_en.EN.items():
            if "{" not in german:
                continue
            parts = re.split(r"\{(\w+)\}", german)
            regex = "".join(
                _capture(part) if index % 2 else re.escape(part) for index, part in enumerate(parts)
            )
            compiled.append((re.compile(f"^{regex}$", re.DOTALL), english))
        _TEMPLATES = (*key, compiled)
    return _TEMPLATES[2]


def _lookup(text: str) -> str | None:
    found = catalog_en.EN.get(text)
    if found is not None and "{" not in text:
        return found
    for pattern, english in _templates():
        match = pattern.match(text)
        if match:
            values = {
                k: (_lookup(v) or v) if k.endswith(_FREE_TEXT) else v
                for k, v in match.groupdict().items()
            }
            return english.format(**values)
    # „ConfigError: <Meldung>“ (Klassenname und deutscher Text, wie das Einrichtungsprotokoll sie bildet)
    typed = re.match(r"^(\w+(?:Error|Exception)): (.+)$", text, re.DOTALL)
    if typed and (inner := _lookup(typed.group(2))):
        return f"{typed.group(1)}: {inner}"
    return found


def translate(text: str, lang: str, **values: object) -> str:
    """Deutsch bleibt unverändert. Englisch: genauer Treffer im Katalog, sonst ein Muster mit
    {Name}-Platzhaltern, sonst der deutsche Text (und ein Eintrag in MISSING)."""
    if lang != DEFAULT:
        found = _lookup(text) if not values else catalog_en.EN.get(text)
        if found is None:
            MISSING.add(text)
        else:
            text = found
    return text.format(**values) if values else text


def pick_language(chosen: str | None, accept_language: str | None) -> str:
    """Wahl des Administrators, sonst die beste unterstützte Sprache aus `Accept-Language`, sonst Deutsch."""
    if chosen in LANGUAGES:
        return str(chosen)
    ranked: list[tuple[float, int, str]] = []
    for index, part in enumerate((accept_language or "").split(",")):
        tag, _, params = part.strip().partition(";")
        code = tag.strip().lower().split("-")[0]
        if code not in LANGUAGES:
            continue
        quality = 1.0
        if params.strip().startswith("q="):
            try:
                quality = float(params.strip()[2:])
            except ValueError:
                continue
        ranked.append((-quality, index, code))
    return min(ranked)[2] if ranked else DEFAULT
