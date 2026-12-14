"""Erzeugt wiki/ aus docs/. Die Wiki-Seiten sind Kopien, Änderungen gehören nach docs/.

Aufruf: python scripts/build_wiki.py
Veröffentlichen (erst wenn das Repository öffentlich ist und die erste Wiki-Seite im Browser
gespeichert wurde): den Inhalt von wiki/ in ein Verzeichnis kopieren, das auf
https://github.com/netmon24/PRTG-Grafana.wiki.git zeigt, committen und pushen.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPIES = {
    "Ausrollen.md": "ausrollen.md",
    "Betreiber-Handbuch.md": "betreiber-handbuch.md",
    "Tag-Anleitung.md": "tag-anleitung.md",
    "Datenfluss.md": "datenfluss.md",
}
COPIES_EN = {
    "Deployment.md": "en/deployment.md",
    "Operator-Handbook.md": "en/operator-handbook.md",
    "Tag-Guide.md": "en/tag-guide.md",
    "Data-Flow.md": "en/data-flow.md",
}
NOTE_EN = (
    "> This page is a copy of `docs/{doc}` in the repository. "
    "Please make changes there; the wiki is regenerated from it.\n\n"
)
NOTE = (
    "> Diese Seite ist eine Kopie von `docs/{doc}` im Repository. "
    "Änderungen bitte dort machen, das Wiki wird daraus neu erzeugt.\n\n"
)
HOME = """# PRTG-Grafana

Ihre PRTG-Daten, frei auswertbar: Dieses Paket von netmon24 holt Messwerte und Zustände aus einem oder mehreren PRTG-Servern, speichert sie ein Jahr lang und zeigt sie in 13 fertigen Grafana-Dashboards. Kunden und Kollegen bauen daraus eigene Ansichten, ohne etwas zu programmieren. PRTG wird nur gelesen.

Ein Verwaltungsportal im Browser richtet Kunden und PRTG-Server ein. Dateien bearbeiten müssen Sie dafür nicht.

## Anleitungen
{links}
## Auf einen Blick
- Fertige Images: `ghcr.io/netmon24/prtg-grafana:<Version>` (für Intel/AMD und ARM)
- Quelltext, Versionen und Änderungsprotokoll: im Repository `netmon24/PRTG-Grafana`
- Fragen und Fehler: bitte als Issue im Repository melden. Sicherheitslücken nicht öffentlich, sondern wie in `SECURITY.md` beschrieben.
"""
HOME_EN = """
---

# PRTG-Grafana (English)

Your PRTG data, free to analyze: this package from netmon24 fetches measurements and states from one or more PRTG servers, stores them for a year and shows them in 13 ready-made Grafana dashboards. Customers and colleagues build their own views from them without programming. PRTG is read only. The language is chosen per customer: German or English, for Grafana and all dashboards.

## Guides
{links}"""
SUMMARIES_EN = {
    "Deployment.md": "Step by step onto a server (Docker or Portainer), update, back up",
    "Operator-Handbook.md": "Ongoing operation: customers, certificates, troubleshooting, limits",
    "Tag-Guide.md": "Build your own views with PRTG tags",
    "Data-Flow.md": "What the collector does: from PRTG to InfluxDB",
}
SUMMARIES = {
    "Ausrollen.md": "Schritt für Schritt auf einen Server bringen (Docker oder Portainer), aktualisieren, sichern",
    "Betreiber-Handbuch.md": "Der laufende Betrieb: Kunden, Zertifikate, Fehlersuche, Grenzen",
    "Tag-Anleitung.md": "Eigene Ansichten über PRTG-Tags bauen",
    "Datenfluss.md": "Was der Collector tut: von PRTG bis InfluxDB",
}


def _wiki_links(text: str) -> str:
    """Verweise zwischen den Anleitungen (docs/...) werden im Wiki zu Verweisen auf die Wiki-Seiten."""
    by_doc = {Path(doc).name: page.removesuffix(".md") for page, doc in {**COPIES, **COPIES_EN}.items()}
    return re.sub(
        r"\]\((?:\.\./|en/)?([a-z-]+\.md)\)",
        lambda m: f"]({by_doc[m.group(1)]})" if m.group(1) in by_doc else m.group(0),
        text,
    )


def build(out: Path) -> None:
    out.mkdir(exist_ok=True)
    pages = [page.removesuffix(".md") for page in COPIES]
    for page, doc in COPIES.items():
        source = (ROOT / "docs" / doc).read_text(encoding="utf-8")
        (out / page).write_text(NOTE.format(doc=doc) + _wiki_links(source), encoding="utf-8")
    for page, doc in COPIES_EN.items():
        source = (ROOT / "docs" / doc).read_text(encoding="utf-8")
        (out / page).write_text(NOTE_EN.format(doc=doc) + _wiki_links(source), encoding="utf-8")
    pages_en = [page.removesuffix(".md") for page in COPIES_EN]
    links = "".join(f"- [[{p}]]: {SUMMARIES[p + '.md']}\n" for p in pages)
    links_en = "".join(f"- [[{p}]]: {SUMMARIES_EN[p + '.md']}\n" for p in pages_en)
    home = HOME.format(links=links) + HOME_EN.format(links=links_en)
    (out / "Home.md").write_text(home, encoding="utf-8")
    sidebar = "".join(f"- [[{p}]]\n" for p in ("Home", *pages))
    sidebar_en = "".join(f"- [[{p}]]\n" for p in pages_en)
    (out / "_Sidebar.md").write_text(
        f"**PRTG-Grafana**\n\n{sidebar}\n**English**\n\n{sidebar_en}", encoding="utf-8"
    )


def main() -> None:
    build(ROOT / "wiki")


if __name__ == "__main__":
    main()
