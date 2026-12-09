"""Briefaufbau nach DIN 5008 fuer alle Belege, die verschickt werden (2026-12-09).

Rueckmeldung des Kunden: gefaltet und in einen Fensterumschlag gesteckt,
stand die Anschrift nicht im Fenster. Sie begann 15 mm vom linken Rand (das
Fenster bei 20 mm) und je nach Vorlage auf einer anderen Hoehe; Falzmarken
gab es keine.

`services/templates/brief.py` legt die Geometrie einmal fest. Teil 1 prueft
das HTML der acht Vorlagen (entsteht auch ohne Pango), Teil 2 misst im
gesetzten Dokument nach (WeasyPrint; unter Windows uebersprungen, im Container
und in der CI laeuft er).
"""
import os
import re
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services.templates import brief  # noqa: E402

VORLAGEN = BACKEND / "services" / "templates"
BRIEFE = ("sales_quote", "order_confirmation", "purchase_order", "invoice",
          "storno_invoice", "credit_note", "dunning", "delivery_note")
#: Interne Blaetter: kein Brief, kein Fenster.
KEIN_BRIEF = ("running_sheet", "packing_list")


def _angebot():
    import test_angebot_pdf
    return test_angebot_pdf._html()


def _ab():
    import test_ab_pdf
    return test_ab_pdf._html()


def _bestellung():
    import test_bestellung_pdf as t
    return t._service().generate_purchase_order_html(t._bestellung(), t.LIEFERANT, language="de")


def _rechnung():
    import test_rechnung_pdf
    return test_rechnung_pdf._html()


def _storno():
    import test_storno_pdf
    return test_storno_pdf._html()


def _gutschrift():
    import test_gutschrift_pdf
    return test_gutschrift_pdf._html()


def _mahnung():
    import test_mahnlauf
    return test_mahnlauf._render([test_mahnlauf._zeile()])


def _lieferschein():
    import test_lieferschein_pdf
    return test_lieferschein_pdf._html()


BELEGE = {
    "Angebot": _angebot, "Auftragsbestätigung": _ab, "Bestellung": _bestellung,
    "Rechnung": _rechnung, "Storno": _storno, "Gutschrift": _gutschrift,
    "Mahnung": _mahnung, "Lieferschein": _lieferschein,
}
JEDER_BELEG = pytest.mark.parametrize("beleg", list(BELEGE))


# ---------------------------------------------------------------------------
# Teil 1: die Geometrie und das HTML
# ---------------------------------------------------------------------------

def test_die_anschrift_liegt_im_fenster():
    """Die festen Masse passen zusammen: Absenderzeile und Anschrift liegen
    im Fenster eines Umschlags DIN lang, mit Luft zu dessen Raendern."""
    fenster_unten = brief.FENSTER_OBEN + brief.FENSTER_HOEHE
    fenster_rechts = brief.FENSTER_LINKS + brief.FENSTER_BREITE
    assert (brief.FENSTER_LINKS, brief.FENSTER_OBEN, fenster_rechts, fenster_unten) == (20, 45, 110, 90)
    assert brief.FENSTER_OBEN < brief.ABSENDER_OBEN < brief.FENSTER_OBEN + 3
    assert brief.FENSTER_LINKS + 3 <= brief.RAND_LINKS
    assert brief.RAND_LINKS + brief.ANSCHRIFT_BREITE <= fenster_rechts - 3
    # Der Platz bis zum unteren Fensterrand bleibt frei.
    assert brief.ABSENDER_OBEN + brief.ANSCHRIFT_HOEHE >= fenster_unten - 5
    assert brief.FALZMARKEN == (105.0, 210.0)


def test_abstand_der_absenderzeile_folgt_dem_seitenrand():
    """Was die Vorlage ueber der Absenderzeile schon hat, wird abgezogen."""
    assert ".absender { margin-top: 10.00mm;" in brief.brief_css(rand_oben=36)
    mit_logo = brief.brief_css(rand_oben=15, davor=brief.px(62))
    assert f".absender {{ margin-top: {46 - 15 - 62 * 25.4 / 96:.2f}mm;" in mit_logo
    # Falzmarken relativ zum Satzspiegel, 5 mm von der Papierkante.
    assert ".falz1 { top: 69.0mm; }" in brief.brief_css(rand_oben=36)
    assert ".falz2 { top: 195.0mm; }" in brief.brief_css(rand_oben=15)
    assert "left: -20.0mm" in brief.brief_css(rand_oben=36)


@pytest.mark.parametrize("vorlage", BRIEFE)
def test_jede_briefvorlage_nutzt_den_gemeinsamen_aufbau(vorlage):
    """Sucher: keine Briefvorlage setzt ihre Anschrift wieder von Hand."""
    quelle = (VORLAGEN / f"{vorlage}.py").read_text(encoding="utf-8")
    assert "brief_css(" in quelle, vorlage
    assert "{FALZMARKEN_HTML}" in quelle, vorlage
    rand = re.search(r"margin:\s*([\d.]+)mm\s+[\d.]+mm\s+[\d.]+mm\s+([\d.]+)mm", quelle)
    assert rand, vorlage
    assert float(rand.group(2)) == brief.RAND_LINKS, (vorlage, rand.group(0))
    # Der uebergebene obere Rand ist der der Vorlage.
    aufruf = re.search(r"brief_css\(rand_oben=([\d.]+)", quelle)
    assert aufruf and float(aufruf.group(1)) == float(rand.group(1)), vorlage
    assert 'class="fenster"' in quelle or "empfaenger fenster" in quelle or "anschriften(" in quelle


@pytest.mark.parametrize("vorlage", KEIN_BRIEF)
def test_interne_blaetter_bleiben_wie_sie_sind(vorlage):
    assert "brief_css" not in (VORLAGEN / f"{vorlage}.py").read_text(encoding="utf-8")


@JEDER_BELEG
def test_html_traegt_fenster_und_falzmarken(beleg):
    html = BELEGE[beleg]()
    assert html.count('class="falz falz1"') == 1 and html.count('class="falz falz2"') == 1
    assert html.count('class="absender"') == 1
    assert 'class="fenster"' in html or 'class="empfaenger fenster"' in html
    assert re.search(r"margin:\s*[\d.]+mm\s+[\d.]+mm\s+[\d.]+mm\s+25mm", html), beleg


# ---------------------------------------------------------------------------
# Teil 2: im gesetzten Dokument nachgemessen
# ---------------------------------------------------------------------------

MM_JE_PX = 25.4 / 96


@pytest.fixture(scope="module")
def gesetzt():
    """Seite 1 jedes Belegs als Liste der Boxen mit ihrem Element."""
    weasyprint = pytest.importorskip("weasyprint")
    seiten = {}

    def setzen(beleg):
        if beleg not in seiten:
            try:
                dokument = weasyprint.HTML(string=BELEGE[beleg]()).render()
            except (OSError, AttributeError) as exc:
                # Ohne Pango kann WeasyPrint nicht setzen (Windows).
                pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
            seite = dokument.pages[0]._page_box
            seiten[beleg] = [b for b in seite.descendants() if getattr(b, "element", None) is not None]
        return seiten[beleg]
    return setzen


def _box(boxen, klasse):
    """Die aeusserste Box eines Elements mit dieser Klasse, in mm:
    ``(links, oben, rechts, unten)`` ab der Papierkante."""
    treffer = [b for b in boxen if klasse in (b.element.get("class") or "").split()]
    assert treffer, klasse
    b = treffer[0]
    return tuple(round(v * MM_JE_PX, 1) for v in (
        b.position_x, b.position_y, b.position_x + b.margin_width(), b.position_y + b.margin_height()))


@JEDER_BELEG
def test_absenderzeile_und_anschrift_stehen_im_fenster(gesetzt, beleg):
    boxen = gesetzt(beleg)
    fenster_rechts = brief.FENSTER_LINKS + brief.FENSTER_BREITE
    fenster_unten = brief.FENSTER_OBEN + brief.FENSTER_HOEHE

    links, oben, rechts, unten = _box(boxen, "fenster")
    assert links == brief.RAND_LINKS, (beleg, links)
    assert rechts <= fenster_rechts, (beleg, rechts)
    assert brief.FENSTER_OBEN < oben and unten <= fenster_unten, (beleg, oben, unten)

    # Die Absenderzeile: ihr Text beginnt bei 46 mm (die Box selbst traegt
    # den Abstand nach oben als Aussenrand).
    zeile = [b for b in boxen if "absender" in (b.element.get("class") or "").split()][0]
    text_oben = round((zeile.position_y + zeile.margin_top) * MM_JE_PX, 1)
    assert text_oben == brief.ABSENDER_OBEN, (beleg, text_oben)
    assert round(zeile.position_x * MM_JE_PX, 1) == brief.RAND_LINKS
    assert text_oben < oben


@JEDER_BELEG
def test_falzmarken_bei_105_und_210_mm(gesetzt, beleg):
    boxen = gesetzt(beleg)
    for klasse, soll in (("falz1", 105.0), ("falz2", 210.0)):
        links, oben, rechts, _unten = _box(boxen, klasse)
        assert oben == soll, (beleg, klasse, oben)
        # Am linken Papierrand, vor dem Text.
        assert 0 < links < rechts < brief.FENSTER_LINKS, (beleg, links, rechts)


@JEDER_BELEG
def test_unter_dem_fenster_ist_der_platz_frei(gesetzt, beleg):
    """Im Fenster darf nichts anderes erscheinen: der naechste Inhalt links
    beginnt erst unter 90 mm."""
    boxen = gesetzt(beleg)
    fenster_unten = brief.FENSTER_OBEN + brief.FENSTER_HOEHE
    for tag in ("h1",):
        titel = [b for b in boxen if b.element.tag == tag]
        for b in titel:
            assert b.position_y * MM_JE_PX + b.margin_top * MM_JE_PX >= fenster_unten, (beleg, tag)
