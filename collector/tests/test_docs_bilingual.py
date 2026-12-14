"""Anleitungen auf Deutsch und Englisch: Paare, Verweise, kein Deutsch in den englischen Texten."""

import re
from pathlib import Path

import pytest
from german import looks_german

ROOT = Path(__file__).resolve().parents[2]
PAIRS = [
    ("README.md", "README.en.md"),
    ("docs/ausrollen.md", "docs/en/deployment.md"),
    ("docs/betreiber-handbuch.md", "docs/en/operator-handbook.md"),
    ("docs/tag-anleitung.md", "docs/en/tag-guide.md"),
    ("docs/datenfluss.md", "docs/en/data-flow.md"),
]


@pytest.mark.parametrize(("de", "en"), PAIRS)
def test_every_user_doc_has_an_english_counterpart(de, en):
    assert (ROOT / de).is_file() and (ROOT / en).is_file()
    german, english = (ROOT / de).read_text("utf-8"), (ROOT / en).read_text("utf-8")
    # Ähnlicher Umfang: eine gekürzte Übersetzung fällt auf
    assert 0.6 < len(english) / len(german) < 1.5, (de, len(german), len(english))
    assert english.count("\n## ") == german.count("\n## ")


@pytest.mark.parametrize(("de", "en"), PAIRS)
def test_language_links_resolve(de, en):
    for name, other in ((de, en), (en, de)):
        path = ROOT / name
        text = path.read_text("utf-8")
        assert Path(other).name in text, f"{name} verweist nicht auf {other}"
        for target in re.findall(r"\]\(([^)#\s]+)\)", text):
            if target.startswith(("http", "mailto")):
                continue
            assert (path.parent / target).exists(), f"{name}: {target}"


@pytest.mark.parametrize(("_de", "en"), PAIRS)
def test_english_docs_have_no_german_text(_de, en):
    text = (ROOT / en).read_text("utf-8")
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)  # Befehle und Beispielausgaben
    text = re.sub(r"`[^`\n]*`", "", text)
    found = []
    for line in text.splitlines():
        if line.startswith(("Deutsch:", ">")) or "|" in line and "-" * 3 in line:
            continue
        if looks_german(line):
            found.append(line.strip()[:100])
    assert not found, found


def test_wiki_has_both_languages(load_script, tmp_path):
    build_wiki = load_script("build_wiki")
    build_wiki.build(tmp_path)
    for page in ("Deployment", "Operator-Handbook", "Tag-Guide", "Data-Flow"):
        assert (tmp_path / f"{page}.md").is_file()
        assert f"[[{page}]]" in (tmp_path / "_Sidebar.md").read_text("utf-8")
        assert f"[[{page}]]" in (tmp_path / "Home.md").read_text("utf-8")


def test_export_includes_english_docs_and_excludes_internal(load_script, tmp_path):
    export = load_script("export_public")
    out = tmp_path / "public"
    export.build(ROOT, out)
    for _de, en in PAIRS:
        assert (out / en).is_file(), en
    assert not (out / "docs/01-projektkontext.md").exists()
