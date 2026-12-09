"""Die Masszeile in Einkaufsanfrage-Mail **und** Beleg-PDFs: alle Masse in
einer Zeile, „mm“ einmal am Ende, darunter klein die Legende.

Stand 2026-12-09 (Rueckmeldung des Kunden zum Bestell-PDF): ``160 x 250 + 50
mm``. Eine Regel fuer beide (`utils/format.masszeile`, `masslegende`).

Davor:
* PDF: ``160 x 250 mm`` und darunter ``Klappe: 50 mm`` als eigene Zeile
* Mail seit 2026-12-04: ``160 x 250 mm + 50 mm`` (jedes Mass mit eigenem „mm“)
* Mail davor: ``160 x 250 + K 50 mm`` - Kuerzel, nirgends erklaert und je
  Sprache anders („K“ war deutsch die Klappe, tuerkisch die Falten)

Regeln:
* ein weiteres Mass: ``200 x 300 + 42 mm``, **ohne** Legende
* mehrere: ``200 x 300 + 35 + 42 mm``, darunter klein
  ``Breite x Länge + Falten + Klappe``
* Rollenware ohne Laenge: ``400 + 30 mm`` mit ``Breite + Bodenfalte``
* Gruppe „Weitere Maße“ der Mail: die Legende einmal ueber der Liste, wenn
  sie fuer alle Groessen gilt, sonst unter jeder Groesse

Reine Unit-Tests - kein Server noetig.
"""
import asyncio
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import-0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services.email_service import EmailService  # noqa: E402
from services.pdf_service import EXTRA_DIM_FIELDS, PDFService  # noqa: E402
from utils.format import WEITERE_MASSE, masslegende, masszeile  # noqa: E402

DIENST = EmailService()
LEGENDE = '<div style="color:#888;font-size:0.85em;">{}</div>'


def _pos(**felder):
    return {"id": "p1", "position_number": 1, "article_name": "Beutel",
            "width": 200, "length": 300, **felder}


def _beide(positionen, sprache="de"):
    """Mail und Vorschau - beide muessen dieselbe Masszeile zeigen."""
    anfrage = {"inquiry_number": "EA-1", "items": positionen}
    return (DIENST.generate_purchase_inquiry_email_html(anfrage, None, sprache),
            DIENST.generate_purchase_inquiry_positions_html(anfrage, language=sprache))


# ---------------------------------------------------------------------------
# Die eine Regel (`utils/format`)
# ---------------------------------------------------------------------------

def test_ohne_weiteres_mass_wie_bisher():
    assert masszeile(_pos()) == "200 x 300 mm"
    assert masslegende(_pos()) == ""
    assert masszeile({"width": 400}) == "Breite 400 mm"
    assert masszeile({"length": 300}, "en") == "Length 300 mm"
    assert masszeile({}) == ""


def test_ein_weiteres_mass_ohne_legende():
    """Das Beispiel des Kunden: 160 x 250 mit Klappe 50."""
    pos = {"width": 160, "length": 250, "flap": 50}
    assert masszeile(pos) == "160 x 250 + 50 mm"
    assert masslegende(pos) == ""
    # Das Angebot nennt unter dem Format immer, was die Zahlen bedeuten.
    assert masslegende(pos, immer=True) == "Breite x Länge + Klappe"


def test_mm_steht_nur_einmal():
    for pos in (_pos(flap=42), _pos(flap=42, folds=35), {"width": 400, "bottom_fold": 30},
                _pos(bottom_width=1, bottom_fold=2, header_size=3, side_pocket=4, folds=5, flap=6)):
        zeile = masszeile(pos)
        assert zeile.count("mm") == 1 and zeile.endswith(" mm"), zeile


def test_mehrere_weitere_masse_mit_legende():
    pos = _pos(flap=42, folds=35)
    assert masszeile(pos) == "200 x 300 + 35 + 42 mm"
    assert masslegende(pos) == "Breite x Länge + Falten + Klappe"


def test_reihenfolge_wie_das_formular():
    """Zahlen und Legende folgen derselben Liste (`WEITERE_MASSE`)."""
    werte = {"bottom_width": 1, "bottom_fold": 2, "header_size": 3,
             "side_pocket": 4, "folds": 5, "flap": 6}
    assert [feld for feld, _ in WEITERE_MASSE] == list(werte)
    assert EXTRA_DIM_FIELDS is WEITERE_MASSE      # der alte Name bleibt importierbar
    pos = _pos(**werte)
    assert masszeile(pos) == "200 x 300 + 1 + 2 + 3 + 4 + 5 + 6 mm"
    assert masslegende(pos) == \
        "Breite x Länge + Breite unten + Bodenfalte + Header + Seitentasche + Falten + Klappe"


@pytest.mark.parametrize("sprache, legende", [
    ("de", "Breite x Länge + Bodenfalte + Klappe"),
    ("en", "Width x Length + Bottom gusset + Flap"),
    ("tr", "En x Boy + Taban körüğü + Kapak"),
])
def test_legende_in_der_belegsprache(sprache, legende):
    pos = _pos(bottom_fold=30, flap=42)
    assert masslegende(pos, sprache) == legende
    # Die Zahlen sind in jeder Sprache dieselben - kein Kuerzel.
    assert masszeile(pos, sprache) == "200 x 300 + 30 + 42 mm"


def test_leere_und_null_masse_zaehlen_nicht():
    pos = _pos(flap=42, folds=0, header_size="", bottom_fold=None)
    assert masszeile(pos) == "200 x 300 + 42 mm"
    assert masslegende(pos) == ""


def test_zahlen_im_pdf_deutsch_in_der_mail_ohne_komma():
    pos = _pos(flap=12.5, folds=35.0)
    assert masszeile(pos) == "200 x 300 + 35 + 12,5 mm"                      # PDF: `masszahl`
    assert DIENST._format_dimensions_full(pos) == "200 x 300 + 35 + 12.5 mm"  # Mail: `_fmt_dim`


def test_rollenware_mit_einem_weiteren_mass_hat_eine_legende():
    """Das Wort „Breite“ steht dann nicht mehr in der Zahlenzeile - die
    Legende traegt es, schon bei einem einzigen weiteren Mass."""
    pos = {"width": 400, "bottom_fold": 30}
    assert masszeile(pos) == "400 + 30 mm"
    assert masslegende(pos) == "Breite + Bodenfalte"
    assert masslegende(pos, "en") == "Width + Bottom gusset"


def test_nur_laenge_mit_weiteren_massen():
    pos = {"length": 300, "flap": 42, "folds": 35}
    assert masszeile(pos) == "300 + 35 + 42 mm"
    assert masslegende(pos) == "Länge + Falten + Klappe"


def test_nur_weitere_masse_gehen_nicht_verloren():
    """Ohne Breite und Laenge stehen die weiteren Masse trotzdem da, mit
    Legende schon bei einem einzigen (die Mail liess sie bis 2026-12-09 weg)."""
    assert masszeile({"flap": 42, "folds": 35}) == "35 + 42 mm"
    assert masslegende({"flap": 42, "folds": 35}) == "Falten + Klappe"
    assert masszeile({"flap": 42}) == "42 mm"
    assert masslegende({"flap": 42}) == "Klappe"


# ---------------------------------------------------------------------------
# Einkaufsanfrage: Mail und Vorschau
# ---------------------------------------------------------------------------

def test_mail_und_vorschau_zeigen_zahlen_und_legende():
    for html in _beide([_pos(flap=42, folds=35)]):
        assert "<div>200 x 300 + 35 + 42 mm</div>" in html, html
        legende = LEGENDE.format("Breite x Länge + Falten + Klappe")
        assert legende in html
        # Die Legende steht direkt unter der Masszeile.
        assert html.index("200 x 300 + 35 + 42 mm") < html.index(legende)


def test_mail_ein_weiteres_mass_ohne_legende():
    for html in _beide([_pos(flap=42)]):
        assert "<div>200 x 300 + 42 mm</div>" in html
        assert "font-size:0.85em" not in html
        assert "Klappe" not in html


def test_mail_nie_doppelt_mm_und_keine_kuerzel():
    alles = _pos(bottom_width=1, bottom_fold=2, header_size=3, side_pocket=4, folds=5, flap=6)
    for sprache in ("de", "en", "tr"):
        for html in _beide([alles], sprache):
            assert "mm +" not in html, sprache
            for kuerzel in ("BF ", "BU ", "ST ", "BG ", "SG ", "FL ", "AK ", "TG ", "YK ", "KP "):
                assert kuerzel not in html, (sprache, kuerzel)


def _gruppe(*positionen):
    return [{**p, "id": f"p{i}", "position_number": i, "group_id": "g"}
            for i, p in enumerate(positionen, start=1)]


def test_gruppe_gleiche_masse_legende_einmal_oben():
    for html in _beide(_gruppe(_pos(flap=42, folds=35),
                               _pos(width=250, length=350, flap=42, folds=40))):
        legende = LEGENDE.format("Breite x Länge + Falten + Klappe")
        assert html.count(legende) == 1, html
        assert html.index(legende) < html.index("200 x 300 + 35 + 42 mm")
        assert "250 x 350 + 40 + 42 mm" in html


def test_gruppe_verschiedene_masse_legende_je_groesse():
    for html in _beide(_gruppe(_pos(flap=42, folds=35),
                               _pos(width=250, length=350, bottom_fold=30, side_pocket=40))):
        erste = LEGENDE.format("Breite x Länge + Falten + Klappe")
        zweite = LEGENDE.format("Breite x Länge + Bodenfalte + Seitentasche")
        assert html.count(erste) == 1 and html.count(zweite) == 1, html
        # Jede Legende unter ihrer Groesse.
        assert (html.index("200 x 300 + 35 + 42 mm") < html.index(erste)
                < html.index("250 x 350 + 30 + 40 mm") < html.index(zweite))


def test_gruppe_nur_eine_groesse_braucht_eine_legende():
    for html in _beide(_gruppe(_pos(flap=42), _pos(width=250, length=350, flap=42, folds=40))):
        legende = LEGENDE.format("Breite x Länge + Falten + Klappe")
        assert html.count(legende) == 1
        assert html.index("250 x 350 + 40 + 42 mm") < html.index(legende)
        assert html.count("font-size:0.85em") == 1


def test_gruppe_je_ein_weiteres_mass_ohne_legende():
    for html in _beide(_gruppe(_pos(flap=42), _pos(width=250, length=350, flap=45))):
        assert "200 x 300 + 42 mm" in html and "250 x 350 + 45 mm" in html
        assert "font-size:0.85em" not in html


# ---------------------------------------------------------------------------
# Beleg-PDFs
# ---------------------------------------------------------------------------

def _pdf_dienst():
    dienst = PDFService()
    dienst.set_company_info({"company_name": "Testfirma"})
    dienst.set_translation_data({}, [])
    dienst.set_templates_data({})
    dienst.set_cliche_multipliers({})
    return dienst


def test_pdf_alle_masse_in_einer_zeile():
    """Das Beispiel vom Foto des Kunden: nicht mehr „160 x 250 mm“ und
    darunter „Klappe: 50 mm“, sondern eine Zeile."""
    specs = _pdf_dienst()._build_item_specs(
        {"width": 160, "length": 250, "flap": 50}, {}, "tr", {}, {})
    assert specs[0] == "160 x 250 + 50 mm"
    text = "\n".join(specs)
    assert "Kapak" not in text and "Klappe" not in text
    assert "160 x 250 mm" not in text


def test_pdf_legende_klein_unter_der_masszeile():
    specs = _pdf_dienst()._build_item_specs(_pos(flap=42, folds=35), {}, "de", {}, {})
    assert specs[0] == "200 x 300 + 35 + 42 mm"
    assert specs[1] == ('<span class="masslegende" style="font-size: 85%; color: #555;">'
                        'Breite x Länge + Falten + Klappe</span>')
    en = _pdf_dienst()._build_item_specs(_pos(flap=42, folds=35), {}, "en", {}, {})
    assert "Width x Length + Folds + Flap" in en[1]


def test_pdf_ohne_weiteres_mass_unveraendert():
    specs = _pdf_dienst()._build_item_specs(_pos(), {}, "de", {}, {})
    assert specs[0] == "200 x 300 mm"
    assert "masslegende" not in "\n".join(specs)


def test_pdf_nie_die_alte_zeile_mit_namen():
    alles = _pos(bottom_width=1, bottom_fold=2, header_size=3, side_pocket=4, folds=5, flap=6)
    for sprache in ("de", "en", "tr"):
        text = "\n".join(_pdf_dienst()._build_item_specs(alles, {}, sprache, {}, {}))
        assert ": 1 mm" not in text and " | " not in text, sprache
        assert text.count(" mm") == 1, sprache


def test_angebot_format_mit_legende_auch_bei_einem_mass():
    """Im Angebot steht unter dem Format immer, was die Zahlen bedeuten."""
    dienst = _pdf_dienst()
    t = {"format_hinweis": "Breite x Länge"}
    html = dienst._angebot_format({"width": 160, "length": 250, "flap": 50}, t, "de")
    assert html == '<b>160 x 250 + 50 mm</b><br><span class="k">Breite x Länge + Klappe</span>'
    ohne = dienst._angebot_format({"width": 160, "length": 250}, t, "de")
    assert ohne == '<b>160 x 250 mm</b><br><span class="k">Breite x Länge</span>'
    assert dienst._angebot_format({"width": 400}, t, "de") == "<b>Breite 400 mm</b>"
    assert dienst._angebot_format({}, t, "de") == "–"


def test_rechnungstext_nutzt_dieselbe_zeile():
    from routes.invoices import build_article_description

    text = asyncio.run(build_article_description({"width": 160, "length": 250, "flap": 50}))
    assert text.splitlines()[0] == "160 x 250 + 50 mm"
    zwei = asyncio.run(build_article_description(_pos(flap=42, folds=35)))
    assert zwei.splitlines()[0] == "200 x 300 + 35 + 42 mm (Breite x Länge + Falten + Klappe)"
    assert "Klappe:" not in text and "Klappe:" not in zwei


def test_keine_zweite_liste_der_weiteren_masse():
    """Sucher: die Liste steht nur in `utils/format` - bis 2026-12-09 stand
    sie auch im PDF-Dienst und, nur deutsch, im Rechnungsrouter."""
    backend = Path(__file__).resolve().parent.parent
    for datei in ("services/pdf_service.py", "services/email_service.py", "routes/invoices.py"):
        quelle = (backend / datei).read_text(encoding="utf-8")
        assert "'Bodenfalte'" not in quelle and '"Bodenfalte"' not in quelle, datei
