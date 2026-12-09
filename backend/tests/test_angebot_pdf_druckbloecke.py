"""
Angebots-PDF mit Preis je Kombination (Schritt C, CLAUDE.md 5.4/5.5i).

* **Altbestand unveraendert:** das HTML der festen Altbeleg-Angebote
  (`tests/_altbeleg_angebote.py`) ist Zeichen fuer Zeichen das vor dem Umbau
  (Hash je Sprache, erzeugt mit dem Stand vor Schritt C).
* **Mehr als ein angebotener Druck:** Block je Druck - „Druck: …“, je
  Material „Preis / 1.000 <Material>:“, „Klischeekosten:“ dieses Drucks
  (Grundbetrag x Faktor seiner Farbanzahl, unbedruckt keine); die
  Klischeezeile an den Druckeigenschaften entfaellt. de/en/tr.
* **Nur angebotene Zeilen:** nicht angebotene Materialien und Drucke stehen
  weder in den Eigenschaften noch in der Preistabelle.
* Eine Optik-Alternative ist eine eigene Materialzeile (mit Optik).
* Spiegel: `utils/angebotstabelle.angebotstabelle` <->
  `sales/quote/pdfStaffeln.angebotsTabelle` (Node).
* Kette ueber die API: Einkaufsanfrage mit Material- und Druck-Alternative,
  zwei Mengen, eine Kombination nicht angeboten -> Angebot -> VK -> PDF.
"""
import hashlib
import json
import os
import random
import re
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _node import js_aufrufen  # noqa: E402
from utils.angebotstabelle import angebotstabelle  # noqa: E402
from utils.preiszeilen import kombinationen  # noqa: E402

#: sha256 des Angebots-HTML von `_altbeleg_angebote.angebot()` vor Schritt C
#: (Stand c19e5c5b..3f3c2230, `test_angebot_pdf._service()`, KUNDE, KONTEXT).
#:
#: Neu gesetzt am 2026-12-09 (Briefaufbau nach DIN 5008 und Kopfblock ohne
#: Fax). Der Zeilenvergleich des deutschen HTML vorher/nachher zeigte genau
#: diese Unterschiede und sonst keinen: linker Seitenrand 25 statt 15 mm, die
#: Regeln aus `brief_css`, die beiden Falzmarken, die Anschrift in
#: ``<div class="fenster">``, der Kopfblock in ``<div class="infoblock">`` und
#: die fehlende Fax-Zeile. Der Positionsblock des Altbelegs blieb gleich.
REFERENZ = {
    "de": "4ebe02196ef4dc73ec160dcf6987cada286d5febcbb022e06128eca5eda90744",
    "en": "e948d6419c1ef5b1f9f1703d5cf9e8c12bc8caffb1b60dc6bed61e9c17816518",
    "tr": "8034924b7426092284744ef77beac97b59b7e63ef6047ae8833acf13d4dc47a4",
}


def _t():
    """`test_angebot_pdf` erst beim Aufruf laden: es zieht WeasyPrint (im
    Container), die Spiegeltests laufen auch ohne."""
    import test_angebot_pdf
    return test_angebot_pdf


@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_altbeleg_html_unveraendert(sprache):
    import _altbeleg_angebote
    html = _t()._html(_altbeleg_angebote.angebot(), sprache=sprache)
    assert hashlib.sha256(html.encode()).hexdigest() == REFERENZ[sprache]


# ---------------------------------------------------------------------------
# Feste Faelle
# ---------------------------------------------------------------------------

def _z(material, dicke, seiten, farben, menge, vk, **extra):
    return {"material": material, "material_thickness": dicke, "print_sides": seiten,
            "color_count": farben, "quantity": menge, "selected_vk_per_1000": vk,
            "key_version": 2, "is_offered": True, **extra}


def _zwei_drucke(**extra):
    """Wie das abgenommene Muster: LDPE 40 / OPP 35 x 2-farbig / 1-farbig x
    10.000 / 25.000; dazu PET 12 und ein unbedruckter Druck, beide nicht
    angeboten."""
    zeilen = []
    for seiten, farben, preise in (("ds1", "fz2", (98, 80)), ("ds1", "fz1", (94.5, 77.2))):
        for mat, dicke, faktor in (("ldpe", 40, 1), ("hdpe", 35, 0.9)):
            for menge, preis in zip((10000, 25000), preise):
                zeilen.append(_z(mat, dicke, seiten, farben, menge, round(preis * faktor, 2)))
    zeilen.append(_z("pet", 12, "ds1", "fz2", 10000, 50, is_offered=False))
    zeilen.append(_z("ldpe", 40, "none", None, 10000, 40, is_offered=False))
    pos = _t()._pos(material="ldpe", material_thickness=40, print_sides="ds1", color_count="fz2",
                    cliche_costs=150, quantity=10000,
                    material_alternatives=[{"material": "hdpe", "material_thickness": 35},
                                           {"material": "pet", "material_thickness": 12}],
                    print_alternatives=[{"print_sides": "ds1", "color_count": "fz1"},
                                        {"print_sides": "none"}],
                    staffed_prices=[{"quantity": 10000}, {"quantity": 25000}], variants=zeilen)
    pos.update(extra)
    return pos


def _block(html, sprache="de"):
    """Der sichtbare Text ab dem Positionsblock."""
    text = _t()._text(html)
    return text[text.index("Poz. 1" if sprache == "tr" else "Pos. 1"):]


def test_zwei_drucke_bloecke_wie_im_muster():
    t = _t()
    html = t._html(t._angebot(_zwei_drucke()))
    block = _block(html)
    assert ("Stückzahl: 10.000 25.000 "
            "Druck: 1-seitig / 2 Farben "
            "Preis / 1.000 LDPE 40 µ: 98,00 € 80,00 € "
            "Preis / 1.000 HDPE 35 µ: 88,20 € 72,00 € "
            "Klischeekosten: 150,00 € pro Farbe × 2 Klischees = 300,00 € (einmalig) "
            "Druck: 1-seitig / 1 Farbe "
            "Preis / 1.000 LDPE 40 µ: 94,50 € 77,20 € "
            "Preis / 1.000 HDPE 35 µ: 85,05 € 69,48 € "
            "Klischeekosten: 150,00 € pro Farbe × 1 Klischee = 150,00 € (einmalig) "
            "Versandkosten:") in block, block
    # Druckeigenschaften ohne Klischee, nur angebotene Drucke
    assert "Druckeigenschaften: 1-seitig / 2 Farben alternativ 1-seitig / 1 Farbe Beuteleigenschaften" in block
    # nur angebotene Materialien, je eine Zeile
    assert "Materialeigenschaften: HDPE" not in block
    assert "Materialeigenschaften: LDPE 40 µ HDPE 35 µ Format" in block
    assert "PET" not in block and "unbedruckt" not in block
    # die Ueberschrift ueber die ganze Breite, Stil inline (das Stylesheet bleibt)
    assert re.search(r'<tr class="druck"><td colspan="3" style="[^"]+">Druck: 1-seitig / 2 Farben</td></tr>',
                     html)


@pytest.mark.parametrize("sprache,kopf,klischee", [
    ("en", "Print: 1-sided / 2 Farben", "Cliché costs: 150.00 € per color × 2 clichés = 300.00 € (one-off)"),
    ("tr", "Baskı: tek taraflı / 2 Farben", "Klişe bedeli: Renk başına 150,00 € × 2 klişe = 300,00 € (tek seferlik)"),
])
def test_zwei_drucke_uebersetzt(sprache, kopf, klischee):
    t = _t()
    block = _block(t._html(t._angebot(_zwei_drucke()), sprache=sprache), sprache)
    assert kopf in block, block
    assert klischee in block, block


def test_unbedruckter_block_ohne_klischee_und_ohne_grundbetrag_keine_zeile():
    t = _t()
    pos = _zwei_drucke()
    for v in pos["variants"]:
        if v["print_sides"] == "none":
            v["is_offered"] = True
    block = _block(t._html(t._angebot(pos)))
    # HDPE hat unbedruckt keine angebotene Zeile, steht dort also nicht
    assert "Druck: unbedruckt Preis / 1.000 LDPE 40 µ: 40,00 € – Versandkosten:" in block, block
    assert "alternativ 1-seitig / 1 Farbe" in block and "unbedruckt" in block
    ohne = _block(t._html(t._angebot(_zwei_drucke(cliche_costs=None))))
    assert "Klischeekosten" not in ohne


def test_ein_druck_mit_voller_identitaet_aufbau_wie_bisher():
    """Nur der Hauptdruck angeboten: kein Block, Klischee an den
    Druckeigenschaften, nicht angebotene Materialien fehlen."""
    t = _t()
    pos = _zwei_drucke()
    for v in pos["variants"]:
        if v["color_count"] == "fz1":
            v["is_offered"] = False
    block = _block(t._html(t._angebot(pos)))
    assert "Druck:" not in block.replace("Druckeigenschaften:", "")
    assert ("Druckeigenschaften: 1-seitig / 2 Farben Klischeekosten pro Farbe: 150,00 € × 2 Klischees "
            "= 300,00 € (einmalig)") in block, block
    assert "Preis / 1.000 LDPE 40 µ: 98,00 € 80,00 € Preis / 1.000 HDPE 35 µ: 88,20 € 72,00 €" in block
    assert "PET" not in block and "alternativ" not in block


def test_ein_druck_alternative_ohne_vk_als_text():
    t = _t()
    pos = _zwei_drucke()
    for v in pos["variants"]:
        if v["color_count"] == "fz1":
            v["is_offered"] = False
        if v["material"] == "hdpe":
            v["selected_vk_per_1000"] = None
    block = _block(t._html(t._angebot(pos)))
    assert "Materialeigenschaften: LDPE 40 µ alternativ HDPE 35 µ Format" in block, block
    assert "Preis / 1.000 HDPE" not in block


def test_optik_alternative_eigene_materialzeile():
    t = _t()
    zeilen = [_z("hdpe", 78, "ds1", "fz1", 10000, 20, material_look="transparent"),
              _z("hdpe", 78, "ds1", "fz1", 10000, 21, material_look="weiss")]
    pos = t._pos(material_look="transparent", variants=zeilen,
                 material_alternatives=[{"material": "hdpe", "material_thickness": 78,
                                         "material_look": "weiss"}])
    block = _block(t._html(t._angebot(pos)))
    assert "Materialeigenschaften: HDPE 78 µ, transparent HDPE 78 µ, weiss Format" in block, block
    assert "Preis / 1.000 HDPE 78 µ, transparent: 20,00 € Preis / 1.000 HDPE 78 µ, weiss: 21,00 €" in block


def test_mehr_als_vier_mengen_klischee_nur_im_ersten_spaltenblock():
    t = _t()
    mengen = [5000, 10000, 20000, 30000, 50000]
    zeilen = [_z("ldpe", 40, s, f, m, 10 + i) for s, f in (("ds1", "fz2"), ("ds1", "fz1"))
              for i, m in enumerate(mengen)]
    pos = t._pos(material="ldpe", material_thickness=40, print_sides="ds1", color_count="fz2",
                 cliche_costs=50, quantity=5000, variants=zeilen,
                 print_alternatives=[{"print_sides": "ds1", "color_count": "fz1"}],
                 staffed_prices=[{"quantity": m} for m in mengen])
    html = t._html(t._angebot(pos))
    assert html.count('<tr class="druck">') == 4                       # zwei Drucke x zwei Spaltenbloecke
    assert html.count("Klischeekosten:") == 2


def test_ab_bestellung_und_rechnung_stuerzen_nicht_ab():
    """AB-, Bestell- und Rechnungs-PDF bleiben unveraendert; Zeilen mit
    ``key_version`` 2 und nicht angebotene duerfen sie nicht abbrechen."""
    t = _t()
    pos = {**_zwei_drucke(), "selected_quantity": 25000, "approved": True}
    s = t._service()
    ab = s.generate_order_confirmation_html(
        {"confirmation_number": "AB-2026-1", "items": [pos], "created_at": "2026-10-21T10:00:00"},
        t.KUNDE)
    assert "AB-2026-1" in ab
    bestellung = s.generate_purchase_order_html(
        {"order_number": "BEST-2026-1", "items": [pos], "created_at": "2026-10-21T10:00:00"}, {})
    assert "BEST-2026-1" in bestellung
    rechnung = s.generate_invoice_html(
        {"invoice_number": "AR-2026-1", "items": [{**pos, "unit_price": 0.08, "total_price": 2000}],
         "invoice_date": "2026-10-21"}, t.KUNDE)
    assert "AR-2026-1" in rechnung


# ---------------------------------------------------------------------------
# Spiegel Python <-> Browser
# ---------------------------------------------------------------------------

def _zufall(rnd):
    mats = [("ldpe", 40, None), ("hdpe", 35, None), ("ldpe", 40, "weiss"), ("pet", 12, None)]
    drucke = [("ds1", "fz2", None), ("ds1", "fz1", None), ("none", None, None), ("ds2", "fz2", "logo")]
    haupt_m, *alt_m = rnd.sample(mats, rnd.randint(1, 3))
    haupt_d, *alt_d = rnd.sample(drucke, rnd.randint(1, 3))
    mengen = rnd.sample([5000, 10000, 20000, "30000"], rnd.randint(0, 3))
    pos = {"material": haupt_m[0], "material_thickness": haupt_m[1], "material_look": haupt_m[2],
           "print_sides": haupt_d[0], "color_count": haupt_d[1], "print_motif": haupt_d[2],
           "quantity": mengen[0] if mengen else 0,
           "staffed_prices": [{"quantity": m} for m in mengen],
           "material_alternatives": [{"material": m, "material_thickness": d, "material_look": o}
                                     for m, d, o in alt_m],
           "print_alternatives": [{"print_sides": s, "color_count": f, "print_motif": mo}
                                  for s, f, mo in alt_d]}
    zeilen = []
    for kombi in kombinationen(pos):
        for menge in (mengen or [None]):
            if rnd.random() < 0.1:
                continue
            zeilen.append({**{k: kombi[k] for k in ("material", "material_thickness", "material_look",
                                                    "compound_materials", "print_sides", "color_count",
                                                    "print_motif")},
                           "quantity": menge, "key_version": 2 if rnd.random() < 0.9 else 1,
                           "is_offered": rnd.random() < 0.8,
                           "selected_vk_per_1000": rnd.choice([None, 0, 55, "61.5", 70.25])})
    if rnd.random() < 0.2:
        zeilen.append({"material": "pp", "material_thickness": 9, "quantity": 5000, "key_version": 2,
                       "selected_vk_per_1000": 33})
    rnd.shuffle(zeilen)
    pos["variants"] = zeilen
    return pos


def test_angebotstabelle_spiegel():
    rnd = random.Random(1127)
    faelle = [_zwei_drucke() if i == 0 else _zufall(rnd) for i in range(500)]
    js = js_aufrufen("components/sales/quote/pdfStaffeln.js", "angebotsTabelle", [[p] for p in faelle])
    py = [json.loads(json.dumps(angebotstabelle(p))) for p in faelle]
    assert js == py
    assert sum(1 for p in py if p and len(p["drucke"]) > 1) > 100     # die Stichprobe hat Bloecke


def test_hinweis_staffeln_ohne_preis_je_druckblock():
    pos = _zwei_drucke()
    pos["variants"][3]["selected_vk_per_1000"] = None                  # HDPE 35, 2 Farben, 25.000
    js = js_aufrufen("components/sales/quote/pdfStaffeln.js", "staffelnOhnePreis", [[pos]])[0]
    assert js == [{"menge": 25000, "material": "hdpe 35 µ", "druck": "ds1 / fz2"}]


# ---------------------------------------------------------------------------
# Kette ueber die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_AngebotDruckbloecke")
    yield d
    d.aufraeumen()


def test_api_einkaufsanfrage_angebot_pdf_mit_druckbloecken(daten):
    import copy
    import io
    from _testdaten import TIMEOUT
    PyPDF2 = pytest.importorskip("PyPDF2")

    lieferant = daten.lieferant()
    werte = {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
             "color_count": "2", "quantity": 10000, "cliche_costs": 50,
             "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}],
             "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
             "print_alternatives": [{"print_sides": "two_sided", "color_count": "4"}]}
    ea = daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(), **werte)])
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = []
    for i, kombi in enumerate(kombinationen(position)):
        angeboten = not (kombi["material"] == "hdpe" and kombi["print_sides"] == "two_sided")
        for menge in (10000, 20000):
            zeilen.append({**{k: kombi[k] for k in ("material", "material_thickness", "material_look",
                                                    "compound_materials", "print_sides", "color_count",
                                                    "print_motif")},
                           "quantity": menge, "key_version": 2, "is_offered": angeboten,
                           "is_base": i == 0 and menge == 10000,
                           "purchase_price_per_1000": 50.0 + i if angeboten else None,
                           "supplier_id": lieferant["id"] if angeboten else None,
                           "supplier_name": lieferant["name"] if angeboten else None,
                           "delivery_time_min": 3, "delivery_time_max": 4})
    items = copy.deepcopy(daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"])
    items[0]["variants"] = zeilen
    r = daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}", json={"items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    qid = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")

    angebot = daten.lesen(f"/api/sales-quotes/{qid}")
    for v in angebot["items"][0]["variants"]:
        if v["is_offered"]:
            v["selected_vk_per_1000"] = 100.0 if v["quantity"] == 10000 else 90.0
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": angebot["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    gespeichert = daten.lesen(f"/api/sales-quotes/{qid}")
    assert gespeichert["subtotal"] >= 1000.0                           # Basis: LDPE x einseitig x 10.000

    pdf = daten.s.get(f"{BASE_URL}/api/sales-quotes/{qid}/pdf", timeout=60)
    assert pdf.status_code == 200, pdf.text[:300]
    # Kleinschreibung: ohne gepflegte Produkteinstellungen steht der Schluessel.
    text = re.sub(r"\s+", "", " ".join(s.extract_text() or ""
                                       for s in PyPDF2.PdfReader(io.BytesIO(pdf.content)).pages)).lower()
    # Wie Druckseiten und Farbanzahl heissen, haengt von den Produkteinstellungen
    # der Datenbank ab ("1-seitig / 2 Farben" ohne, "einseitig / 2-farbig" mit
    # gepflegten Optionen) - geprueft wird deshalb nur der Aufbau.
    assert re.search(r"druckeigenschaften:[^:]+alternativ[^:]+(beutel|material)eigenschaften:", text), text
    assert text.count("druck:") == 2, text
    assert text.count("klischeekosten:") == 2, text
    assert "materialeigenschaften:ldpe50µhdpe30µformat" in text, text
    assert "preis/1.000hdpe30µ:100,00€90,00€klischeekosten" in text, text   # nur im angebotenen Druck
    assert text.count("preis/1.000hdpe30µ") == 1, text
    assert text.count("preis/1.000ldpe50µ") == 2, text


# ---------------------------------------------------------------------------
# Nach der Freigabe (Schritt D): das Angebots-PDF zeigt weiter das Angebotene
# ---------------------------------------------------------------------------

def _freigegeben(pos, **gewaehlt):
    """Wie `freigabeAuswahl.freigabePosition`: die gewaehlte Spezifikation in
    den Hauptfeldern, die angebotene in `offered_spec`."""
    from utils.preiszeilen import SPEZ_FELDER
    return {**pos, "offered_spec": {f: pos.get(f) for f in SPEZ_FELDER}, **gewaehlt,
            "approved": True}


def test_nach_freigabe_der_druck_alternative_wie_angeboten():
    """Freigabe HDPE 35 x 1-farbig x 25.000: Druckeigenschaften,
    Materialeigenschaften und beide Druck-Bloecke stehen wie vor der Freigabe."""
    t = _t()
    pos = _zwei_drucke()
    vorher = _block(t._html(t._angebot(pos)))
    nachher = _block(t._html(t._angebot(_freigegeben(
        pos, material="hdpe", material_thickness=35, color_count="fz1", selected_quantity=25000,
        selected_material_alt=0, selected_print_alt=0))))
    assert nachher == vorher
    assert "Druck: 1-seitig / 2 Farben" in nachher and "Druck: 1-seitig / 1 Farbe" in nachher
    assert "Materialeigenschaften: LDPE 40 µ HDPE 35 µ Format" in nachher


def test_nach_freigabe_altbestand_ohne_zeilen_ohne_dublette():
    """Ohne Preiszeilen (bisheriger Weg): mit `offered_spec` steht der
    angebotene Druck als Hauptauswahl, die gewaehlte Alternative nur unter
    „alternativ“ - vorher stand sie zweimal da."""
    t = _t()
    pos = t._pos(material="ldpe", material_thickness=40, print_sides="ds1", color_count="fz2",
                 cliche_costs=150, quantity=10000, price_per_1000=98.0,
                 print_alternatives=[{"print_sides": "ds1", "color_count": "fz1"}], variants=[])
    vorher = _block(t._html(t._angebot(pos)))
    nachher = _block(t._html(t._angebot(_freigegeben(
        pos, color_count="fz1", selected_quantity=10000, selected_print_alt=0))))
    assert "Druckeigenschaften: 1-seitig / 2 Farben alternativ 1-seitig / 1 Farbe" in nachher, nachher
    assert nachher == vorher
