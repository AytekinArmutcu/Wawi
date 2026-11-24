"""Keine Seite laedt alle Produkte samt aller Artikel (seit 2026-11-24).

Anlass: Aus dem Altsystem kommen rund 1.000 Produkte mit zusammen bis zu
100.000 Artikeln. Ein Produkt ist ein Dokument in `articles`, seine Artikel
stecken darin als `variants[]`. `GET /articles` liefert jedes Produkt samt
allen Artikeln - gemessen 68 MB in 2-3 s -, und 14 Stellen im Frontend luden
das fuer eine Auswahl. Seitdem gilt (CLAUDE.md §5.10, „Produktauswahl“):

* Auswahlfelder nehmen `GET /articles/lookup` ueber
  `shared/useProduktAuswahl` - alle Produkte, ohne Artikel.
* Die Artikel eines **gewaehlten** Produkts laedt `mitArtikeln`
  (`GET /articles/{id}`), einen einzelnen Artikel `utils/produktAuswahl.ladeArtikel`
  (`GET /articles/variants/{id}`).
* Die Nummernsuche laeuft am Server: `shared/useArtikelSuche`
  (`GET /articles/variant-search`).

Der Sucher meldet jedes `apiClient.get('/articles')` ohne Parameter - in
einfachen, doppelten oder Backtick-Anfuehrungszeichen, auch mit Leerraum.
Ein Aufruf mit Parametern oder einem laengeren Pfad (`/articles/lookup`,
`/articles/${id}`) faellt nicht darunter.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

#: Datei -> Begruendung. Jede Ausnahme braucht einen Grund.
AUSNAHMEN = {
    "components/ArticlesPage.js": (
        "Die Produktliste selbst zeigt und durchsucht die Artikel aller "
        "Produkte (`matchArticles`); ihr Umbau auf seitenweises Laden ist ein "
        "eigener Folgeauftrag. Danach gehoert die Ausnahme gestrichen."
    ),
}

#: `apiClient.get('/articles')` - der Pfad endet mit dem Anfuehrungszeichen,
#: danach kommt nur noch die schliessende Klammer.
MUSTER = re.compile(r"""apiClient\s*\.\s*get\s*\(\s*(['"`])/articles\1\s*\)""")


def _fundstellen():
    for datei in sorted([*FRONTEND.rglob("*.js"), *FRONTEND.rglob("*.jsx")]):
        if ".test." in datei.name:
            continue
        relativ = datei.relative_to(FRONTEND).as_posix()
        text = datei.read_text(encoding="utf-8")
        for m in MUSTER.finditer(text):
            yield relativ, text.count("\n", 0, m.start()) + 1


def test_keine_seite_laedt_alle_produkte_samt_artikeln():
    treffer = [f"{datei}:{zeile}" for datei, zeile in _fundstellen() if datei not in AUSNAHMEN]
    assert not treffer, (
        "Alle Produkte samt Artikeln geladen - fuer eine Auswahl "
        "`shared/useProduktAuswahl` (GET /articles/lookup), fuer die Artikel "
        "eines gewaehlten Produkts `mitArtikeln`, fuer einen Artikel "
        "`utils/produktAuswahl.ladeArtikel`, fuer die Nummernsuche "
        "`shared/useArtikelSuche`:\n  " + "\n  ".join(treffer))


def test_ausnahmen_gibt_es_noch_und_sie_greifen():
    """Eine Ausnahme fuer eine Datei, die es nicht mehr gibt oder die das
    Muster nicht mehr enthaelt, gehoert gestrichen."""
    gefunden = {datei for datei, _ in _fundstellen()}
    for datei, grund in AUSNAHMEN.items():
        assert grund.strip(), datei
        assert (FRONTEND / datei).exists(), datei
        assert datei in gefunden, f"{datei} laedt nicht mehr alle Produkte - Ausnahme streichen"


def test_selbsttest_der_sucher_sieht_das_muster():
    for quelle in (
        "apiClient.get('/articles')",
        'apiClient.get("/articles")',
        "apiClient.get(`/articles`)",
        "apiClient .get( '/articles' )",
        "const r = await apiClient.get(\n  '/articles'\n);",
    ):
        assert MUSTER.search(quelle), quelle
    for quelle in (
        "apiClient.get('/articles/lookup')",
        "apiClient.get('/articles/variant-search', { params: { q } })",
        "apiClient.get(`/articles/${id}`)",
        "apiClient.get(`/articles/variants/${variantId}`)",
        "apiClient.get('/articles', { params: { skip } })",
        "apiClient.get('/articles?q=x')",
        "apiClient.post('/articles', daten)",
        "apiClient.get('/decorated-articles')",
        "apiClient.get('/stock-articles')",
    ):
        assert not MUSTER.search(quelle), quelle


def test_der_sucher_liest_ueberhaupt_dateien():
    """Ein Sucher ohne Dateien waere still gruen."""
    assert len(list(FRONTEND.rglob("*.js"))) >= 200
    assert any(datei == "components/ArticlesPage.js" for datei, _ in _fundstellen())
