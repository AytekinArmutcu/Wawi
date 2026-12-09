"""Meterware: Breite ohne Laenge (seit 2026-11-26).

Folie auf Rolle hat keine Laenge, die Gewichtsformel „Pro 1.000 Meter“ rechnet
nur mit der Breite. Belege, Mails und Oberflaeche zeigten dann einen Strich als
Ersatz: „400 x - mm“. Seitdem steht dort „Breite 400 mm“ (fehlt nur die
Breite: „Länge 300 mm“), die Regel einmal je Seite:
`utils/format.masse_text` ↔ `frontend/src/components/shared/masse.js`.

Dazu das Produktkennzeichen `has_length` (Vorgabe an), das die Formulare
das Feld „Länge“ ausblenden laesst; der Server leert nichts.

Teil 1: der Helfer und sein Spiegel im Browser (Node, sonst uebersprungen).
Teil 2: die echten HTML-Generatoren von Beleg-PDF und Mail.
Teil 3: Sucher - kein Strich als Ersatz im Masstext unter services/ und routes/.
Teil 4: `has_length` in der Produktauswahl (Unit und `GET /articles/lookup`).
"""
import os
import re
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.format import mass_fehlt, masse_text  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

# ---------------------------------------------------------------------------
# Teil 1: Helfer und Spiegel
# ---------------------------------------------------------------------------

#: (Breite, Laenge, deutscher Text) - dieselben Faelle laufen durch masse.js.
FAELLE = [
    (400, 300, "400 x 300 mm"),
    (400, None, "Breite 400 mm"),
    (400, "", "Breite 400 mm"),
    (400, 0, "Breite 400 mm"),
    (400, "0", "Breite 400 mm"),
    (400, "0.0", "Breite 400 mm"),
    (400, " ", "Breite 400 mm"),
    (None, 300, "Länge 300 mm"),
    (0, "300", "Länge 300 mm"),
    (None, None, ""),
    ("", 0, ""),
    (0, 0, ""),
    (12.5, None, "Breite 12,5 mm"),
    ("89.0", 67.5, "89 x 67,5 mm"),
    (1.23456, 2, "1,235 x 2 mm"),
    (0.0625, None, "Breite 0,062 mm"),
    (0.1875, 1000, "0,188 x 1000 mm"),
    ("ca. 90", None, "Breite ca. 90 mm"),
    (" 12 ", "7", "12 x 7 mm"),
]


@pytest.mark.parametrize("breite, laenge, text", FAELLE)
def test_masse_text_deutsch(breite, laenge, text):
    assert masse_text(breite, laenge) == text


@pytest.mark.parametrize("sprache, breite_text, laenge_text", [
    ("de", "Breite 400 mm", "Länge 300 mm"),
    ("en", "Width 400 mm", "Length 300 mm"),
    ("tr", "En 400 mm", "Boy 300 mm"),
    ("fr", "Breite 400 mm", "Länge 300 mm"),   # unbekannte Sprache: deutsch
])
def test_masse_text_sprachen(sprache, breite_text, laenge_text):
    assert masse_text(400, None, sprache) == breite_text
    assert masse_text(None, 300, sprache) == laenge_text
    assert masse_text(400, 300, sprache) == "400 x 300 mm"
    assert masse_text(None, None, sprache) == ""


def test_masse_text_optionen():
    assert masse_text(400, None, einheit="") == "Breite 400"
    assert masse_text(400, 300, trenner=" × ") == "400 × 300 mm"
    assert masse_text(1.5, None, "en", zahl=lambda v: f"{float(v):g}") == "Width 1.5 mm"
    assert masse_text(89.0, 67.0, zahl=str) == "89.0 x 67.0 mm"


def test_mass_fehlt():
    for wert in (None, "", "  ", 0, 0.0, "0", "0.0"):
        assert mass_fehlt(wert), wert
    for wert in (1, "5", "abc", 0.1):
        assert not mass_fehlt(wert), wert


def test_spiegel_im_browser():
    """masse.js liefert fuer dieselben Eingaben denselben deutschen Text."""
    from _node import js_aufrufen
    faelle = [[b, l] for b, l, _ in FAELLE]
    assert js_aufrufen("components/shared/masse.js", "masseText", faelle) == \
        [masse_text(b, l) for b, l, _ in FAELLE]


# ---------------------------------------------------------------------------
# Teil 2: Generatoren
# ---------------------------------------------------------------------------

FOLIE = {"id": "p1", "position_number": 1, "article_id": "a1", "article_name": "Folie auf Rolle",
         "variant_number": "7000001", "width": 400, "length": None, "quantity": 1000,
         "price_per_1000": 10.0, "total_price": 10.0}


def _ohne_strich(html):
    assert not re.search(r"x\s*-\s*mm", html), "Strich als Ersatz im Masstext"
    assert "- x" not in html and "None" not in html


def _pdf_service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info({"company_name": "Testfirma"})
    s.set_translation_data({}, [])
    return s


@pytest.mark.parametrize("sprache, text", [("de", "Breite 400 mm"), ("en", "Width 400 mm"),
                                            ("tr", "En 400 mm")])
def test_ab_pdf(sprache, text):
    html = _pdf_service().generate_order_confirmation_html(
        {"confirmation_number": "AB-1", "items": [dict(FOLIE)]}, None, language=sprache)
    assert text in html
    _ohne_strich(html)


def test_angebot_pdf_ohne_hinweis_breite_x_laenge():
    s = _pdf_service()
    html = s.generate_sales_quote_html({"quote_number": "ANG-1", "items": [dict(FOLIE)]},
                                       None, language="de")
    assert "<b>Breite 400 mm</b>" in html
    # Ein einzelnes Mass nennt seinen Namen; „Breite x Länge“ nur unter zwei Zahlen.
    assert "Breite x Länge" not in html
    _ohne_strich(html)
    beide = s.generate_sales_quote_html(
        {"quote_number": "ANG-2", "items": [dict(FOLIE, length=600)]}, None, language="de")
    assert "<b>400 x 600 mm</b>" in beide and "Breite x Länge" in beide


def test_bestellung_pdf_tuerkisch():
    html = _pdf_service().generate_purchase_order_html(
        {"order_number": "BEST-1", "items": [dict(FOLIE)]}, None, language="tr")
    assert "En 400 mm" in html
    _ohne_strich(html)


def test_laufzettel_zeile():
    zeile = _pdf_service()._laufzettel_zeile({"article_name": "Folie", "quantity": 1000},
                                              dict(FOLIE))
    assert "Breite 400 mm" in str(zeile)


def test_masse_escaped():
    """Text aus der Datenbank kommt escaped ins HTML."""
    zeilen = _pdf_service()._build_item_specs(dict(FOLIE, width="<b>x</b>"), {}, "de", {}, {})
    text = "\n".join(zeilen)
    assert "Breite &lt;b&gt;x&lt;/b&gt; mm" in text and "<b>x</b>" not in text


@pytest.mark.parametrize("sprache, legende", [("de", "Breite + Bodenfalte"),
                                               ("en", "Width + Bottom gusset"),
                                               ("tr", "En + Taban körüğü")])
def test_mail_einkaufsanfrage(sprache, legende):
    """Seit 2026-12-04 stehen in der Masszeile nur Zahlen; das Wort „Breite“
    steht in der Legende darunter (vorher „Breite 400 + BF 30 mm“)."""
    from services.email_service import EmailService
    anfrage = {"inquiry_number": "EA-1", "items": [dict(FOLIE, bottom_fold=30)]}
    html = EmailService().generate_purchase_inquiry_email_html(anfrage, None, sprache)
    # „mm“ einmal am Ende (seit 2026-12-09, vorher „400 mm + 30 mm“).
    assert "<div>400 + 30 mm</div>" in html
    assert legende in html
    _ohne_strich(html)


def test_mail_einkaufsanfrage_zahlen_ohne_komma():
    from services.email_service import EmailService
    anfrage = {"inquiry_number": "EA-1", "items": [dict(FOLIE, width=12.5)]}
    assert "Width 12.5 mm" in EmailService().generate_purchase_inquiry_email_html(anfrage, None, "en")


def test_mail_gruppe_und_positionsliste():
    from services.email_service import EmailService
    dienst = EmailService()
    gruppe = {"inquiry_number": "EA-1", "items": [
        dict(FOLIE, id="p1", group_id="g1"),
        dict(FOLIE, id="p2", position_number=2, group_id="g1", width=None, length=None),
    ]}
    html = dienst.generate_purchase_inquiry_email_html(gruppe, None, "de")
    assert "Breite 400 mm" in html
    _ohne_strich(html)
    liste = dienst.generate_purchase_inquiry_positions_html(
        {"inquiry_number": "EA-1", "items": [dict(FOLIE, width=None, length=300)]}, "de")
    assert "Länge 300 mm" in liste
    _ohne_strich(liste)


def test_mail_masse_escaped():
    from services.email_service import EmailService
    html = EmailService().generate_purchase_inquiry_email_html(
        {"inquiry_number": "EA-1", "items": [dict(FOLIE, width="<i>x</i>")]}, None, "de")
    assert "<i>x</i>" not in html and "Breite &lt;i&gt;x&lt;/i&gt; mm" in html


def test_rechnungstext_und_musterlager():
    import asyncio
    from routes.invoices import build_article_description
    from services.sample_service import build_dimensions
    assert "Breite 400 mm" in asyncio.run(build_article_description(dict(FOLIE)))
    # Seit 2026-12-09 die Masszeile der Belege (`utils/format.masszeile`):
    # keine Kuerzel, kein „.0“. Das Wort „Breite“ steht ohne weiteres Mass
    # in der Zeile, mit einem weiteren in der Legende.
    assert build_dimensions({"width": 400, "length": None}) == "Breite 400 mm"
    assert build_dimensions({"width": 400, "length": None, "header_size": 30}) == "400 + 30 mm"
    assert build_dimensions({"width": 100.0, "length": 200.0}) == "100 x 200 mm"
    assert build_dimensions({}) == ""


# ---------------------------------------------------------------------------
# Teil 3: Sucher
# ---------------------------------------------------------------------------

#: Ein Strich als Ersatz vor dem „x“ eines Masstexts: `or '-'} x {`,
#: `.get('width', '-'))} x {` ...
STRICH_ALS_ERSATZ = re.compile(r"""['"]-['"]\s*\)*\s*\}\s*x\s*\{""")


def test_kein_strich_als_ersatz_im_masstext():
    funde = []
    for ordner in ("services", "routes"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
                if STRICH_ALS_ERSATZ.search(zeile):
                    funde.append(f"{datei.relative_to(BACKEND)}:{nr}: {zeile.strip()}")
    assert not funde, "Masstext ueber utils/format.masse_text bauen:\n" + "\n".join(funde)


def test_sucher_findet_das_muster():
    for zeile in ("f\"{w or '-'} x {l or '-'} mm\"",
                  "f\"{esc(masszahl(b)) or '-'} x {esc(masszahl(l)) or '-'} mm\"",
                  "f\"{_e(p.get('width','-'))} x {_e(p.get('length','-'))} mm\""):
        assert STRICH_ALS_ERSATZ.search(zeile), zeile


# ---------------------------------------------------------------------------
# Teil 4: has_length
# ---------------------------------------------------------------------------

def test_auswahl_zeile_laenge():
    from routes.helpers import produkte
    assert produkte.AUSWAHL_KENNZEICHEN["has_length"] is True
    assert produkte.auswahl_zeile({"id": "p"})["has_length"] is True
    assert produkte.auswahl_zeile({"id": "p", "has_length": None})["has_length"] is True
    assert produkte.auswahl_zeile({"id": "p", "has_length": False})["has_length"] is False


def test_modell_vorgabe():
    from models.article import Article, ArticleCreate
    assert ArticleCreate(name="x").has_length is True
    assert Article(name="x").has_length is True
    assert ArticleCreate(name="x", has_length=False).has_length is False


@pytest.fixture
def daten():
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_Meterware")
    yield d
    d.aufraeumen()


@braucht_api
def test_lookup_und_speichern(daten):
    from _testdaten import TIMEOUT
    folie = daten.artikel(has_length=False)
    beutel = daten.artikel()
    r = daten.s.get(f"{BASE_URL}/api/articles/lookup", params={"q": daten.marke}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    zeilen = {z["id"]: z for z in r.json()}
    assert zeilen[folie["id"]]["has_length"] is False
    assert zeilen[beutel["id"]]["has_length"] is True
    # Speichern ohne das Feld faellt auf die Vorgabe zurueck (wie jedes Feld, CLAUDE.md 5.15);
    # die Detailseite schickt es deshalb immer mit.
    r = daten.s.put(f"{BASE_URL}/api/articles/{folie['id']}",
                    json={"name": folie["name"], "has_length": False}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.get(f"{BASE_URL}/api/articles/{folie['id']}", timeout=TIMEOUT)
    assert r.json()["has_length"] is False
