"""
Produkt → Reiter „Artikel“: kein Knopf mehr zum Anlegen von Artikeln.

Seit 2026-10-12 gibt es dort weder „Neuen Artikel erstellen“ noch, beim
leeren Produkt, „Ersten Artikel erstellen“, und auch den Dialog
`ArticleVariantModal` nicht mehr. Artikel entstehen automatisch aus Anfragen
und Angeboten (`_auto_link_articles`). Der Endpunkt `add-variant` bleibt,
er wird nur nicht mehr aus dem Produktstamm gerufen.

Sucher, weil es keinen Browser-Test gibt; die Oberflaeche ist der Vertrag.
"""
from pathlib import Path

KOMPONENTEN = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
REITER = KOMPONENTEN / "article-detail" / "ArticleVariantsTab.js"
SEITE = KOMPONENTEN / "ArticleDetailPage.js"
HOOK = KOMPONENTEN / "article-detail" / "useArticleDetail.js"


def test_kein_knopf_zum_anlegen():
    quelle = REITER.read_text(encoding="utf-8")
    for verboten in ("onAddVariant", "add-variant-btn", "Neuen Artikel erstellen</",
                     "Ersten Artikel erstellen"):
        assert verboten not in quelle, verboten
    assert "Artikel entstehen automatisch" in quelle


def test_dialog_ist_weg():
    assert not (KOMPONENTEN / "article-detail" / "ArticleVariantModal.js").exists()
    seite = SEITE.read_text(encoding="utf-8")
    assert "ArticleVariantModal" not in seite and "showVariantModal" not in seite
    hook = HOOK.read_text(encoding="utf-8")
    assert "add-variant" not in hook and "addVariant" not in hook


def test_aendern_und_loeschen_bleiben():
    """Nummer aendern und Artikel loeschen gibt es weiter."""
    seite = SEITE.read_text(encoding="utf-8")
    assert "onDeleteVariant={ad.deleteVariant}" in seite
    assert "onChangeNumber={ad.changeVariantNumber}" in seite
