"""
Fracht nach dem Warenwert des ganzen Auftrags (seit 2026-11-26, CLAUDE.md 5.6b).

Vorher entschieden drei Stellen verschieden: der Liefertext des Angebots-PDFs
ueber die Summe aller Positionen, die Zelle „Versandkosten“ je Position und
Menge, und die **berechnete** Fracht (Angebot, AB, Rechnung) ueber die
gewaehlte Transportkombination. Gemessen: drei Positionen zu je 400 EUR mit
einzeln gewaehlten Kombinationen ergaben den Satz „Frei Haus“, die Zellen
„Spedition: 85,00 EUR“ - und AB und Rechnung berechneten 255 EUR.

Heute gilt eine Regel (`utils.pricing.auftrag_frei_haus`), gespiegelt im
Browser (`transportKombinationen.auftragFreiHaus`):

* Teil 1: die Regel selbst, ohne API;
* Teil 2: Spiegeltest - dieselben Faelle durch Python und ueber Node durch die
  echte JS-Datei (ohne Node uebersprungen);
* Teil 3: das Angebots-HTML (Satz und Zellen);
* Teil 4: gegen die laufende API - Angebot, AB, AB-PDF, Rechnungs-
  Vorbelegungen, automatische Rechnung, Staffeln, abgewaehlte Position,
  andere Grenze, PDF-Summe = gespeicherte Summe = ZUGFeRD.
"""
import io
import os
import re
import sys
import uuid
from pathlib import Path

import pytest
import requests

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from utils.pricing import (angebotsmengen, auftrag_frei_haus, auftrag_warenwert,  # noqa: E402
                           frachtbetrag, frei_haus, ist_frei_haus, rechnerbetrag, stueckzahl)
from utils.transport_kombinationen import einzel_label_der_menge  # noqa: E402
from _node import js_aufrufen  # noqa: E402

MODUL = "components/sales/quote/transportKombinationen.js"


def _pos(nr, vk=40.0, menge=10000, **extra):
    return {"position_number": nr, "article_name": f"Beutel {nr}", "quantity": menge,
            "price_per_1000": vk, **extra}


def _einzeln(items, werte, auswahl=True):
    """Rechnerdaten: je Position die Einzelkombination der Menge mit ``wert``,
    jede einzeln gewaehlt (Spedition 85 EUR) - der gemessene Fall."""
    kombis, gewaehlt = [], {}
    for i, (pos, wert) in enumerate(zip(items, werte)):
        label = einzel_label_der_menge(pos, i, pos["quantity"])
        kombis.append({"label": label, "wert_eur": wert, "gewicht_kg": 50})
        gewaehlt[label] = {"finalPrice": 85.0, "baseName": "Spedition", "basePrice": 85.0}
    return {"combinations": kombis, "combo_selections": gewaehlt if auswahl else {}}


# ---------------------------------------------------------------------------
# Teil 1: die Regel
# ---------------------------------------------------------------------------

def test_drei_mal_400_ist_frei():
    items = [_pos(1), _pos(2), _pos(3)]
    tcd = _einzeln(items, [400, 400, 400])
    assert auftrag_warenwert(items, tcd) == 1200
    beleg = {"items": items, "transport_calculation_data": tcd, "transport_costs": 255}
    assert ist_frei_haus(beleg, 900) is True
    assert frachtbetrag(beleg, 900) == 0.0
    # transport_costs bleibt am Beleg - nur der berechnete Betrag ist 0
    assert beleg["transport_costs"] == 255


def test_einmal_400_wird_berechnet():
    items = [_pos(1)]
    beleg = {"items": items, "transport_calculation_data": _einzeln(items, [400]),
             "transport_costs": 85}
    assert frachtbetrag(beleg, 900) == 85.0


def test_ohne_rechnerdaten_vk_mal_menge():
    """Ohne Transportkalkulation zaehlt VK x Menge - auch fuer einen von Hand
    eingetragenen Frachtbetrag (vorher: ohne gewaehlte Kombination nie frei)."""
    beleg = {"items": [_pos(1, vk=90)], "transport_costs": 80}
    assert frachtbetrag(beleg, 900) == 0.0
    assert frachtbetrag({"items": [_pos(1, vk=89.99)], "transport_costs": 80}, 900) == 80.0


def test_staffeln_vor_und_nach_der_freigabe():
    pos = _pos(1, staffed_prices=[{"quantity": 10000}, {"quantity": 30000}])
    assert auftrag_warenwert([pos], {}) == 400                       # kleinste Menge
    assert auftrag_frei_haus([pos], {}, 900) is False
    freigegeben = {**pos, "selected_quantity": 30000}
    assert auftrag_warenwert([freigegeben], {}) == 1200               # freigegebene
    assert auftrag_frei_haus([freigegeben], {}, 900) is True


def test_ab_zaehlt_ihre_bestaetigte_menge():
    """Die AB traegt in ``quantity`` die freigegebene Menge (CLAUDE.md 5.5e)."""
    pos = _pos(1, menge=30000, staffed_prices=[{"quantity": 10000}, {"quantity": 30000}])
    assert auftrag_frei_haus([pos], {}, 900) is False
    assert auftrag_frei_haus([pos], {}, 900, bestaetigt=True) is True


def test_ab_mit_basismenge_zaehlt_die_freigegebene():
    """Eine aeltere AB fuehrt in ``quantity`` noch die angebotene Basismenge
    und die freigegebene in ``selected_quantity`` (`effective_quantity`). Es
    zaehlt die freigegebene - sonst waere ein Auftrag ueber 3.000 Stueck frei
    Haus, weil 10.000 angeboten waren (so fiel es in der CI auf:
    `test_ab_pdf.py`, AB mit 53 EUR Fracht)."""
    staffeln = [{"quantity": 3000}, {"quantity": 10000}]
    pos = _pos(1, menge=10000, staffed_prices=staffeln, selected_quantity=3000)
    voll = auftrag_warenwert([_pos(1, menge=10000, staffed_prices=staffeln)], {}, bestaetigt=True)
    teil = auftrag_warenwert([pos], {}, bestaetigt=True)
    assert voll == 400 and teil == 120, (voll, teil)


def test_abgewaehlte_position_zaehlt_nicht_lagerware_schon():
    items = [_pos(1), _pos(2), _pos(3, approved=False)]
    assert auftrag_warenwert(items, {}) == 800
    items = [_pos(1), _pos(2), _pos(3, is_stock_item=True)]
    assert auftrag_warenwert(items, {}) == 1200


def test_eine_position_ohne_wert_macht_unfrei():
    assert auftrag_warenwert([_pos(1, vk=2000), _pos(2, vk=0)], {}) is None
    assert auftrag_frei_haus([_pos(1, vk=2000), _pos(2, vk=0)], {}, 900) is False
    assert auftrag_warenwert([], {}) is None
    assert auftrag_warenwert([_pos(1, menge=0)], {}) is None


def test_andere_grenze():
    items = [_pos(1), _pos(2), _pos(3)]
    assert auftrag_frei_haus(items, {}, 1500) is False
    assert auftrag_frei_haus(items, {}, "1200") is True
    assert auftrag_frei_haus(items, {}, None) is True                 # Vorgabe 900


def test_rechnerwert_geht_vor_vk():
    """Wie Satz und Zelle: der Wert der Einzelkombination, sonst VK x Menge."""
    items = [_pos(1, vk=10)]                                          # VK: 100 EUR
    assert auftrag_warenwert(items, _einzeln(items, [950])) == 950


def test_die_alte_kombinationsregel_gilt_nicht_mehr():
    """Vorher frei, weil die gewaehlte Kombination die Grenze erreichte - auch
    wenn die angebotene kleinste Menge darunter lag."""
    pos = _pos(1, staffed_prices=[{"quantity": 10000}, {"quantity": 30000}])
    gross = einzel_label_der_menge(pos, 0, 30000)
    tcd = {"combinations": [{"label": gross, "wert_eur": 1200}],
           "combo_selections": {gross: {"finalPrice": 0}}}
    assert frachtbetrag({"items": [pos], "transport_calculation_data": tcd,
                         "transport_costs": 85}, 900) == 85.0


def test_belegfracht_der_ab_zaehlt_die_bestaetigte_menge():
    """Jeder Aufruf von `belegfracht` mit einer AB uebergibt ``bestaetigt=True``
    - auch die Rechnung, die ihre Fracht aus der AB holt: dort ueber
    `rechnungsfracht` (seit 2026-11-26, Fracht einmal je Auftrag)."""
    for datei, muster in (("routes/logistics.py", r"belegfracht\(db, ab\b[^)]*\)"),
                          ("routes/helpers/pricing.py", r"belegfracht\(db, ab\b[^)]*\)")):
        quelle = (BACKEND / datei).read_text(encoding="utf-8")
        treffer = re.findall(muster, quelle)
        assert treffer, f"{datei}: kein Aufruf gefunden"
        assert all("bestaetigt=True" in t for t in treffer), (datei, treffer)
    # Beide Vorbelegungen holen die Fracht seit 2026-12-09 ueber
    # `rechnungsentwurf.kopfangaben` - dort steht der eine Aufruf.
    for datei, aufrufe in (("routes/invoices.py", 0),
                          ("routes/helpers/rechnungsentwurf.py", 1),
                          ("routes/warehouse.py", 1)):
        quelle = (BACKEND / datei).read_text(encoding="utf-8")
        assert quelle.count("await rechnungsfracht(db, ") == aufrufe, datei
        assert "belegfracht(" not in quelle, f"{datei}: Rechnungsfracht an `rechnungsfracht` vorbei"
    rechnungen = (BACKEND / "routes/invoices.py").read_text(encoding="utf-8")
    assert rechnungen.count("await kopfangaben(") == 2


def test_nur_eine_fassung_der_regel():
    """Das Angebots-PDF fragt `utils.pricing`, keine eigene Summe mehr."""
    quelle = (BACKEND / "services" / "pdf_service.py").read_text(encoding="utf-8")
    assert "return auftrag_frei_haus(items, tcd, schwelle)" in quelle
    assert "summe +=" not in quelle.split("def angebot_frei_haus")[1].split("\ndef ")[0]


# ---------------------------------------------------------------------------
# Teil 2: Spiegeltest Python <-> Browser
# ---------------------------------------------------------------------------

_STAFFEL = _pos(1, staffed_prices=[{"quantity": 10000}, {"quantity": 30000}])
_VARIANTEN = {"position_number": 2, "article_name": "Folie", "quantity": 5000,
              "variants": [{"quantity": 5000, "selected_vk_per_1000": 50},
                           {"quantity": 20000, "selected_vk_per_1000": 45}]}
FAELLE = [
    ([_pos(1), _pos(2), _pos(3)], _einzeln([_pos(1), _pos(2), _pos(3)], [400, 400, 400]), 900, False),
    ([_pos(1)], _einzeln([_pos(1)], [400]), 900, False),
    ([_pos(1, vk=90)], {}, 900, False),
    ([_pos(1, vk=89.99)], {}, 900, False),
    ([_STAFFEL], {}, 900, False),
    ([{**_STAFFEL, "selected_quantity": 30000}], {}, 900, False),
    ([{**_STAFFEL, "quantity": 30000}], {}, 900, True),
    ([_VARIANTEN], {}, 900, False),
    ([{**_VARIANTEN, "selected_quantity": 20000}], {}, 900, False),
    ([_pos(1), _pos(2), _pos(3, approved=False)], {}, 900, False),
    ([_pos(1, vk=2000), _pos(2, vk=0)], {}, 900, False),
    ([], {}, 900, False),
    (None, None, 900, False),
    ([_pos(1, menge=0)], {}, 900, False),
    ([_pos(1), _pos(2), _pos(3)], {}, 1500, False),
    ([_pos(1), _pos(2), _pos(3)], {}, "1200", False),
    ([_pos(1), _pos(2), _pos(3)], {}, None, False),
    ([_pos(1), _pos(2), _pos(3)], {}, "abc", False),
    ([_pos(1, vk=10)], _einzeln([_pos(1, vk=10)], ["950,50 €"]), 900, False),   # Text als Wert
    ([_pos(1, vk=10)], _einzeln([_pos(1, vk=10)], [True]), 900, False),         # Unsinn
    ([_pos(1, menge="10000")], {}, 300, False),                                  # Menge als Text
    ([_pos(1, menge="1e4")], {}, 300, False),
    ([_pos(1, menge=True)], {}, 300, False),
    ([None, "x", _pos(3)], {}, 300, False),                                       # kaputte Eintraege
    ([{**_pos(1), "variants": [None, {"quantity": 10000, "selected_vk_per_1000": 95}]}], {}, 900, False),
    ([_pos(1, position_number=None)], {"combinations": "kaputt"}, 300, False),
]


def test_python_und_browser_rechnen_denselben_warenwert():
    py = [auftrag_warenwert(items, tcd, bestaetigt=b) for items, tcd, _, b in FAELLE]
    js = js_aufrufen(MODUL, "auftragWarenwert",
                     [[items, tcd, {"bestaetigt": b}] for items, tcd, _, b in FAELLE])
    abweichend = [(i, p, j) for i, (p, j) in enumerate(zip(py, js)) if p != j]
    assert not abweichend, f"Browser und Server rechnen verschieden: {abweichend}"


def test_python_und_browser_entscheiden_gleich():
    py = [auftrag_frei_haus(items, tcd, s, bestaetigt=b) for items, tcd, s, b in FAELLE]
    js = js_aufrufen(MODUL, "auftragFreiHaus",
                     [[items, tcd, s, {"bestaetigt": b}] for items, tcd, s, b in FAELLE])
    assert py == js
    assert any(py) and not all(py), "die Faelle decken beide Ausgaenge ab"


WERTE = [None, "", 0, 400, -5, 900.5, "900", "900,50 €", "1.234,5", "abc", True, False,
         [1], {"a": 1}, "  12 ", float("inf")]


def test_rechnerbetrag_und_stueckzahl_gespiegelt():
    # JSON kennt kein Infinity - der letzte Wert nur auf der Python-Seite.
    werte = WERTE[:-1]
    assert rechnerbetrag(float("inf")) == 0.0 and stueckzahl(float("inf")) == 0
    assert js_aufrufen(MODUL, "rechnerBetrag", [[w] for w in werte]) == [rechnerbetrag(w) for w in werte]
    mengen = werte + ["1e4", "2.5e3", "+7", ".5", "5.", "1_000", "10.000"]
    assert js_aufrufen(MODUL, "stueckzahl", [[w] for w in mengen]) == [stueckzahl(w) for w in mengen]
    assert js_aufrufen(MODUL, "freiHaus", [[w, 900] for w in werte]) == [frei_haus(w, 900) for w in werte]


def test_angebotsmengen_gespiegelt():
    faelle = [_STAFFEL, _VARIANTEN, {"quantity": "x", "staffed_prices": [None, {"quantity": 3}]}, {}]
    assert js_aufrufen(MODUL, "angebotsmengen", [[f] for f in faelle]) == [angebotsmengen(f) for f in faelle]


# ---------------------------------------------------------------------------
# Teil 3: Angebots-HTML - Satz und Zellen
# ---------------------------------------------------------------------------

def _html(items, tcd, regeln=None):
    from services.pdf_service import PDFService
    quote = {"quote_number": "ANG-1", "items": items, "transport_calculation_data": tcd}
    return PDFService().generate_sales_quote_html(
        quote, {"company": "K"}, business_rules=regeln or {"parcel_shipping": {"free_shipping_threshold": 900}})


def _zellen(html):
    zeilen = html.split("Versandkosten:")[1:]
    return [z.split("</tr>")[0] for z in zeilen]


def test_html_frei_satz_und_jede_zelle():
    items = [_pos(1), _pos(2), _pos(3)]
    html = _html(items, {**_einzeln(items, [400, 400, 400]), "country": "de", "results": []})
    assert "<b>Frei</b> Haus" in html and "Unfrei" not in html
    zellen = _zellen(html)
    assert len(zellen) == 3
    assert all("frei Haus" in z for z in zellen)
    assert "Spedition" not in html


def test_html_frei_auch_ohne_kombination():
    """Ohne Rechnerdaten stand dort „–“; geht das Angebot frei, sagt es jede Zelle."""
    html = _html([_pos(1, vk=100)], {})
    assert all("frei Haus" in z for z in _zellen(html))


def test_html_unfrei_zellen_wie_bisher():
    items = [_pos(1)]
    html = _html(items, {**_einzeln(items, [400]), "country": "de", "results": []})
    assert "Unfrei" in html
    assert "Spedition:" in _zellen(html)[0] and "frei Haus" not in _zellen(html)[0]


def test_html_unfrei_grosse_staffel_zeigt_frei():
    """Im Unfrei-Fall bleibt die Zelle je Menge: die Staffel ab der Grenze zeigt
    „frei Haus“ - und wird sie freigegeben, ist die Fracht auch frei."""
    pos = _pos(1, staffed_prices=[{"quantity": 10000}, {"quantity": 30000}])
    klein, gross = (einzel_label_der_menge(pos, 0, m) for m in (10000, 30000))
    tcd = {"country": "de", "results": [],
           "combinations": [{"label": klein, "wert_eur": 400}, {"label": gross, "wert_eur": 1200}],
           "combo_selections": {klein: {"finalPrice": 85.0, "baseName": "Spedition"}}}
    html = _html([pos], tcd)
    assert "Unfrei" in html
    zelle = _zellen(html)[0]
    teile = zelle.split('<td class="v">')[1:]
    assert "Spedition" in teile[0] and "frei Haus" in teile[1]
    assert frachtbetrag({"items": [{**pos, "selected_quantity": 30000}],
                         "transport_calculation_data": tcd, "transport_costs": 85}, 900) == 0.0
    assert frachtbetrag({"items": [{**pos, "selected_quantity": 10000}],
                         "transport_calculation_data": tcd, "transport_costs": 85}, 900) == 85.0


# ---------------------------------------------------------------------------
# Teil 4: gegen die laufende API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 60
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
_LAUF = uuid.uuid4().hex[:6]


@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), f"TEST_FrachtSumme_{_LAUF}")
    yield d
    d.aufraeumen()


def _ok(r, codes=(200, 201)):
    assert r.status_code in codes, f"{r.status_code} {r.text[:400]}"
    return r.json()


def _positionen(daten, lieferant, vks=(40.0, 40.0, 40.0), **extra):
    return [daten.position(daten.artikel(), position_number=i + 1, quantity=10000,
                           price_per_1000=vk, purchase_price_per_1000=20.0,
                           supplier_id=lieferant["id"], supplier_name=lieferant["name"], **extra)
            for i, vk in enumerate(vks)]


def _mit_rechner(daten, angebot, fracht=255.0):
    """Wie der Transportrechner: je Position die Einzelkombination gewaehlt,
    zusammen ``fracht`` am Beleg (der gemessene Fall)."""
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    tcd = _einzeln(angebot["items"], [round(it["quantity"] * it["price_per_1000"] / 1000, 2)
                                      for it in angebot["items"]])
    tcd.update({"country": "de", "results": []})
    angebot.update({"transport_calculation_data": tcd, "transport_costs": fracht,
                    "transport_provider": "Spedition"})
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT))
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")


def _pdf_text(daten, pfad):
    PyPDF2 = pytest.importorskip("PyPDF2")
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    leser = PyPDF2.PdfReader(io.BytesIO(r.content))
    return leser, " ".join(s.extract_text() or "" for s in leser.pages)


@pytest.fixture(scope="module")
def frei_kette(daten):
    """3 x 400 EUR mit Rechner, bis zum Lieferschein."""
    lieferant = daten.lieferant()
    kunde = daten.kunde()
    angebot = daten.angebot(kunde=kunde, positionen=_positionen(daten, lieferant))
    angebot = _mit_rechner(daten, angebot)
    return {"vorher": angebot, **daten.lieferkette(kunde=kunde, angebot=angebot)}


@api
def test_api_angebot_ohne_fracht(daten, frei_kette):
    angebot = frei_kette["vorher"]
    assert angebot["transport_costs"] == 255.0          # bleibt gespeichert
    assert angebot["subtotal"] == 1200.0                 # vorher 1455


@api
def test_api_angebots_pdf_satz_und_zellen(daten, frei_kette):
    _, text = _pdf_text(daten, f"/api/sales-quotes/{frei_kette['angebot']['id']}/pdf")
    kompakt = re.sub(r"\s+", " ", text)
    assert "Frei Haus" in kompakt and "Unfrei" not in kompakt
    assert kompakt.count("frei Haus") >= 3
    assert "Spedition:" not in kompakt


@api
def test_api_ab_aus_der_bestellung_ohne_fracht(daten, frei_kette):
    ab = daten.lesen(f"/api/order-confirmations/{frei_kette['ab']['id']}")
    assert ab["transport_costs"] == 255.0
    assert ab["subtotal"] == 1200.0 and ab["total_amount"] == 1428.0


@api
def test_api_ab_pdf_ohne_frachtzeile(daten, frei_kette):
    _, text = _pdf_text(daten, f"/api/order-confirmations/{frei_kette['ab']['id']}/pdf")
    kompakt = re.sub(r"\s+", "", text)
    assert "(FreiHaus)" in kompakt
    assert "1.428,00" in kompakt and "255,00" not in kompakt


@api
def test_api_rechnung_aus_der_ab_ohne_fracht(daten, frei_kette):
    vor = _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/"
                          f"{frei_kette['ab']['id']}", timeout=TIMEOUT))
    assert vor["transport_costs"] == 0


@api
def test_api_rechnung_aus_dem_lieferschein_ohne_fracht(daten, frei_kette):
    vor = _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/"
                          f"{frei_kette['lieferschein_id']}", timeout=TIMEOUT))
    assert vor["transport_costs"] == 0


@api
def test_api_automatische_rechnung_ohne_fracht_und_eine_summe(daten, frei_kette):
    fracht_id = frei_kette["fracht"]["id"]
    for status in ("packed", "labeled", "ready", "picked_up"):
        _ok(daten.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                        json={"freight_id": fracht_id, "new_status": status}))
    liste = _ok(daten.s.get(f"{BASE_URL}/api/invoices",
                            params={"q": frei_kette["kunde"]["company"]}, timeout=TIMEOUT))
    rechnung = next(i for i in liste if i.get("freight_id") == fracht_id)
    daten.merken(f"/api/invoices/{rechnung['id']}")
    gespeichert = daten.lesen(f"/api/invoices/{rechnung['id']}")
    assert gespeichert["transport_costs"] == 0
    # Die Rechnung speichert keine Summe - die Liste rechnet ueber
    # `document_totals`, dieselbe Stelle wie PDF und XML (CLAUDE.md 5.6).
    assert rechnung["gross_total"] == 1428.0

    leser, text = _pdf_text(daten, f"/api/invoices/{rechnung['id']}/pdf")
    assert "1.428,00" in re.sub(r"\s+", "", text)
    wurzel = leser.trailer["/Root"]
    if "/Names" in wurzel and "/EmbeddedFiles" in wurzel["/Names"]:
        namen = wurzel["/Names"]["/EmbeddedFiles"].get_object()["/Names"]
        xml = namen[1].get_object()["/EF"]["/F"].get_object().get_data().decode("utf-8")
    else:
        # Ohne vollstaendige Firmendaten kommt das PDF ohne XML (CLAUDE.md
        # 5.6); dann die XML aus derselben Rechnung ueber den Generator.
        from einvoice_generator import create_einvoice_generator
        xml = create_einvoice_generator().build_xml(
            gespeichert, company={"name": "Test GmbH"},
            customer=frei_kette["kunde"]).decode("utf-8")
    assert re.search(r"<ram:GrandTotalAmount>1428\.00</ram:GrandTotalAmount>", xml), xml[-800:]
    assert "Frachtkosten" not in xml


@api
def test_api_eine_position_zu_400_mit_fracht(daten):
    lieferant = daten.lieferant()
    angebot = daten.angebot(positionen=_positionen(daten, lieferant, vks=(40.0,)))
    angebot = _mit_rechner(daten, angebot, fracht=85.0)
    assert angebot["subtotal"] == 485.0
    ab = daten.auftragsbestaetigung(daten.freigeben(angebot["id"])["id"])
    assert ab["subtotal"] == 485.0
    vor = _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab['id']}",
                          timeout=TIMEOUT))
    assert vor["transport_costs"] == 85.0
    _, text = _pdf_text(daten, f"/api/sales-quotes/{angebot['id']}/pdf")
    assert "Unfrei" in text


@api
def test_api_staffeln_vor_und_nach_der_freigabe(daten):
    lieferant = daten.lieferant()
    pos = _positionen(daten, lieferant, vks=(40.0,),
                      staffed_prices=[{"quantity": 10000, "price_per_1000": 40.0},
                                      {"quantity": 30000, "price_per_1000": 40.0}])
    angebot = daten.lesen(f"/api/sales-quotes/{daten.angebot(positionen=pos)['id']}")
    angebot["transport_costs"] = 85.0                    # von Hand, ohne Rechner
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT))
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    assert angebot["subtotal"] == 485.0                  # kleinste Menge: 400 EUR
    angebot["items"][0]["selected_quantity"] = 30000
    angebot["items"][0]["approved"] = True
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT))
    _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve", timeout=TIMEOUT))
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    assert angebot["subtotal"] == 1200.0                 # freigegeben: 1.200 EUR, frei
    ab = daten.auftragsbestaetigung(angebot["id"])
    assert ab["items"][0]["quantity"] == 30000 and ab["subtotal"] == 1200.0


@api
def test_api_abgewaehlte_position_zaehlt_nicht(daten):
    lieferant = daten.lieferant()
    angebot = daten.angebot(positionen=_positionen(daten, lieferant))
    angebot = _mit_rechner(daten, angebot)
    angebot["items"][2]["approved"] = False
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT))
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    assert angebot["subtotal"] == 800.0 + 255.0
    _, text = _pdf_text(daten, f"/api/sales-quotes/{angebot['id']}/pdf")
    assert "Unfrei" in text


@api
def test_api_andere_grenze(daten):
    regeln = _ok(daten.s.get(f"{BASE_URL}/api/settings/business-rules", timeout=TIMEOUT))
    vorher = regeln.get("parcel_shipping") or {}
    try:
        _ok(daten.s.put(f"{BASE_URL}/api/settings/business-rules", timeout=TIMEOUT,
                        json={"parcel_shipping": {**vorher, "free_shipping_threshold": 1500}}))
        lieferant = daten.lieferant()
        angebot = _mit_rechner(daten, daten.angebot(positionen=_positionen(daten, lieferant)))
        assert angebot["subtotal"] == 1455.0
        _, text = _pdf_text(daten, f"/api/sales-quotes/{angebot['id']}/pdf")
        assert "Unfrei" in text and "1.500,00" in re.sub(r"\s+", "", text)
    finally:
        _ok(daten.s.put(f"{BASE_URL}/api/settings/business-rules", timeout=TIMEOUT,
                        json={"parcel_shipping": vorher}))
