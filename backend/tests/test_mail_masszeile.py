"""Die Masszeile der Einkaufsanfrage-Mail: nur Zahlen, darunter die Legende
(2026-12-04, vom Nutzer so festgelegt).

Vorher: ``200 x 300 + BF 30 + K 42 mm`` - Kuerzel, die nirgends erklaert waren
und je Sprache anders hiessen („K“ war deutsch die Klappe, tuerkisch die
Falten).

Jetzt stehen nur Zahlen da, jedes Mass mit eigenem „mm“:

* ein weiteres Mass: ``200 x 300 mm + 42 mm``, **ohne** Legende
* mehrere: ``200 x 300 mm + 35 mm + 42 mm``, darunter klein
  ``Breite x Länge + Falten + Klappe``
* Rollenware ohne Laenge: ``400 mm + 30 mm`` mit ``Breite + Bodenfalte``
* Gruppe „Weitere Maße“: die Legende einmal ueber der Liste, wenn sie fuer
  alle Groessen gilt, sonst unter jeder Groesse

Reine Unit-Tests gegen den Mail-Dienst - kein Server noetig.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import-0123456789")

from services.email_service import EmailService  # noqa: E402
from services.pdf_service import EXTRA_DIM_FIELDS  # noqa: E402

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
# Die Zeile mit den Zahlen
# ---------------------------------------------------------------------------

def test_ohne_weiteres_mass_wie_bisher():
    assert DIENST._format_dimensions_full(_pos()) == "200 x 300 mm"
    assert DIENST._masse_legende(_pos()) == ""
    assert DIENST._format_dimensions_full({"width": 400}) == "Breite 400 mm"
    assert DIENST._format_dimensions_full({"length": 300}, "en") == "Length 300 mm"
    assert DIENST._format_dimensions_full({}) == ""


def test_ein_weiteres_mass_ohne_legende():
    pos = _pos(flap=42)
    assert DIENST._format_dimensions_full(pos) == "200 x 300 mm + 42 mm"
    assert DIENST._masse_legende(pos) == ""


def test_mehrere_weitere_masse_mit_legende():
    pos = _pos(flap=42, folds=35)
    assert DIENST._format_dimensions_full(pos) == "200 x 300 mm + 35 mm + 42 mm"
    assert DIENST._masse_legende(pos) == "Breite x Länge + Falten + Klappe"


def test_reihenfolge_wie_formular_und_pdf():
    """Zahlen und Legende folgen derselben Liste (`EXTRA_DIM_FIELDS`)."""
    werte = {"bottom_width": 1, "bottom_fold": 2, "header_size": 3,
             "side_pocket": 4, "folds": 5, "flap": 6}
    assert [feld for feld, _ in EXTRA_DIM_FIELDS] == list(werte)
    pos = _pos(**werte)
    assert DIENST._format_dimensions_full(pos) == \
        "200 x 300 mm + 1 mm + 2 mm + 3 mm + 4 mm + 5 mm + 6 mm"
    assert DIENST._masse_legende(pos) == \
        "Breite x Länge + Breite unten + Bodenfalte + Header + Seitentasche + Falten + Klappe"


@pytest.mark.parametrize("sprache, legende", [
    ("de", "Breite x Länge + Bodenfalte + Klappe"),
    ("en", "Width x Length + Bottom gusset + Flap"),
    ("tr", "En x Boy + Taban körüğü + Kapak"),
])
def test_legende_in_der_sprache_der_mail(sprache, legende):
    pos = _pos(bottom_fold=30, flap=42)
    assert DIENST._masse_legende(pos, sprache) == legende
    # Die Zahlen sind in jeder Sprache dieselben - kein Kuerzel mehr.
    assert DIENST._format_dimensions_full(pos, sprache) == "200 x 300 mm + 30 mm + 42 mm"


def test_leere_und_null_masse_zaehlen_nicht():
    pos = _pos(flap=42, folds=0, header_size="", bottom_fold=None)
    assert DIENST._format_dimensions_full(pos) == "200 x 300 mm + 42 mm"
    assert DIENST._masse_legende(pos) == ""


def test_kommazahl_ohne_dezimalkomma_wie_bisher():
    assert DIENST._format_dimensions_full(_pos(flap=12.5, folds=35.0)) == \
        "200 x 300 mm + 35 mm + 12.5 mm"


# ---------------------------------------------------------------------------
# Rollenware: ohne Laenge
# ---------------------------------------------------------------------------

def test_rollenware_mit_einem_weiteren_mass_hat_eine_legende():
    """Das Wort „Breite“ steht dann nicht mehr in der Zahlenzeile - die
    Legende traegt es, schon bei einem einzigen weiteren Mass."""
    pos = {"width": 400, "bottom_fold": 30}
    assert DIENST._format_dimensions_full(pos) == "400 mm + 30 mm"
    assert DIENST._masse_legende(pos) == "Breite + Bodenfalte"
    assert DIENST._masse_legende(pos, "en") == "Width + Bottom gusset"


def test_nur_laenge_mit_weiteren_massen():
    pos = {"length": 300, "flap": 42, "folds": 35}
    assert DIENST._format_dimensions_full(pos) == "300 mm + 35 mm + 42 mm"
    assert DIENST._masse_legende(pos) == "Länge + Falten + Klappe"


def test_ohne_breite_und_laenge_keine_masszeile():
    """Wie bisher: weitere Masse allein ergeben keine Zeile."""
    assert DIENST._format_dimensions_full({"flap": 42, "folds": 35}) == ""
    assert DIENST._masse_legende({"flap": 42, "folds": 35}) == ""


# ---------------------------------------------------------------------------
# In Mail und Vorschau
# ---------------------------------------------------------------------------

def test_mail_und_vorschau_zeigen_zahlen_und_legende():
    for html in _beide([_pos(flap=42, folds=35)]):
        assert "<div>200 x 300 mm + 35 mm + 42 mm</div>" in html, html
        legende = LEGENDE.format("Breite x Länge + Falten + Klappe")
        assert legende in html
        # Die Legende steht direkt unter der Masszeile.
        assert html.index("200 x 300 mm + 35 mm + 42 mm") < html.index(legende)


def test_mail_ein_weiteres_mass_ohne_legende():
    for html in _beide([_pos(flap=42)]):
        assert "<div>200 x 300 mm + 42 mm</div>" in html
        assert "font-size:0.85em" not in html
        assert "Klappe" not in html


def test_keine_kuerzel_mehr():
    alles = _pos(bottom_width=1, bottom_fold=2, header_size=3, side_pocket=4, folds=5, flap=6)
    for sprache in ("de", "en", "tr"):
        for html in _beide([alles], sprache):
            for kuerzel in ("BF ", "BU ", "ST ", "BG ", "SG ", "FL ", "AK ", "TG ", "YK ", "KP "):
                assert kuerzel not in html, (sprache, kuerzel)


# ---------------------------------------------------------------------------
# Gruppe „Weitere Maße“
# ---------------------------------------------------------------------------

def _gruppe(*positionen):
    return [{**p, "id": f"p{i}", "position_number": i, "group_id": "g"}
            for i, p in enumerate(positionen, start=1)]


def test_gruppe_gleiche_masse_legende_einmal_oben():
    for html in _beide(_gruppe(_pos(flap=42, folds=35),
                               _pos(width=250, length=350, flap=42, folds=40))):
        legende = LEGENDE.format("Breite x Länge + Falten + Klappe")
        assert html.count(legende) == 1, html
        assert html.index(legende) < html.index("200 x 300 mm + 35 mm + 42 mm")
        assert "250 x 350 mm + 40 mm + 42 mm" in html


def test_gruppe_verschiedene_masse_legende_je_groesse():
    for html in _beide(_gruppe(_pos(flap=42, folds=35),
                               _pos(width=250, length=350, bottom_fold=30, side_pocket=40))):
        erste = LEGENDE.format("Breite x Länge + Falten + Klappe")
        zweite = LEGENDE.format("Breite x Länge + Bodenfalte + Seitentasche")
        assert html.count(erste) == 1 and html.count(zweite) == 1, html
        # Jede Legende unter ihrer Groesse.
        assert (html.index("200 x 300 mm + 35 mm + 42 mm") < html.index(erste)
                < html.index("250 x 350 mm + 30 mm + 40 mm") < html.index(zweite))


def test_gruppe_nur_eine_groesse_braucht_eine_legende():
    for html in _beide(_gruppe(_pos(flap=42), _pos(width=250, length=350, flap=42, folds=40))):
        legende = LEGENDE.format("Breite x Länge + Falten + Klappe")
        assert html.count(legende) == 1
        assert html.index("250 x 350 mm + 40 mm + 42 mm") < html.index(legende)
        assert html.count("font-size:0.85em") == 1


def test_gruppe_je_ein_weiteres_mass_ohne_legende():
    for html in _beide(_gruppe(_pos(flap=42), _pos(width=250, length=350, flap=45))):
        assert "200 x 300 mm + 42 mm" in html and "250 x 350 mm + 45 mm" in html
        assert "font-size:0.85em" not in html
