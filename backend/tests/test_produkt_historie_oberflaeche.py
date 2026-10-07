"""
Produkt → Reiter „Historie“: die Oberfläche zeigt, was der Server liefert.

Bis 2026-10-07 stand dort „Historie - In Entwicklung“. Jetzt lädt
`article-detail/ArticleHistoryTab` `GET /articles/{id}/history`, filtert nach
Artikel und Jahr am Server und nach Belegart in der Anzeige, verlinkt die
Belege und nennt die Belegarten, die mangels Recht fehlen. Gerechnet wird im
Browser nichts. Sucher, weil es kein Frontend-Test-Setup gibt (CLAUDE.md §8).
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
SEITE = FRONTEND / "ArticleDetailPage.js"
TAB = FRONTEND / "article-detail" / "ArticleHistoryTab.js"


def test_platzhalter_ist_weg():
    q = SEITE.read_text(encoding="utf-8")
    assert "In Entwicklung" not in q
    assert "<ArticleHistoryTab" in q


def test_reiter_laedt_den_endpunkt_mit_filtern():
    q = TAB.read_text(encoding="utf-8")
    assert "/articles/${articleId}/history?" in q
    assert "params.set('variant_id'" in q and "params.set('jahr'" in q
    assert "ladefehler(" in q


def test_belege_sind_verlinkt():
    q = TAB.read_text(encoding="utf-8")
    for pfad in ("/sales/quotes/", "/sales/order-confirmations/", "/purchase/orders/"):
        assert pfad in q, pfad


def test_fehlende_rechte_werden_genannt_und_kennzahlen_nur_wenn_geliefert():
    q = TAB.read_text(encoding="utf-8")
    assert "daten.sichtbar" in q and "historie-rechte" in q
    assert "!== null" in q


def test_im_browser_wird_nicht_gerechnet():
    """Preise und Summen kommen vom Server - keine eigene Formel."""
    q = TAB.read_text(encoding="utf-8")
    assert not re.search(r"/\s*1000|\*\s*1000|\.reduce\(", q)
