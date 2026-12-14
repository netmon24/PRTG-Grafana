"""Hilfe für Tests: erkennt deutschen Text in Ausgaben, die englisch sein müssen."""

import re

_UMLAUT = re.compile(r"[äöüÄÖÜß]")
_WORDS = re.compile(
    r"\b(und|oder|nicht|bitte|Kunde|Kunden|Verbindung|Fehler|Gerät|Geräte|Zertifikat|"
    r"Zertifikate|Einstellungen|Anmelden|Passwort|Benutzer|wurde|werden|noch|keine|kein|"
    r"für|mit|von|der|die|das|ist|sind)\b"
)


def looks_german(text: str) -> bool:
    return bool(_UMLAUT.search(text) or _WORDS.search(text))
