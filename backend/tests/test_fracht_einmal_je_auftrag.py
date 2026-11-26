"""
Fracht nur auf der ersten Rechnung eines Auftrags (seit 2026-11-26, CLAUDE.md 5.6b).

Wird ein Auftrag in mehreren Lieferungen berechnet - je Lieferschein bzw.
Fracht eine Rechnung -, bekam bis dahin **jede** Rechnung die Fracht der AB:
600 EUR mit 85 EUR Fracht in zwei Lieferungen ergaben zweimal 85 EUR.
Entscheidung des Betreibers: die Fracht steht nur auf der ersten Rechnung.

Die eine Stelle ist `routes/helpers/pricing.rechnungsfracht`, genutzt von
beiden Vorbelegungen (`invoices.py`) und der automatischen Rechnung beim
Warenausgang (`warehouse.py`, dort unter `fracht_sperre` je AB).

* derselbe Auftrag: dieselbe AB, eine Rechnung ganz ohne AB-Bezug ueber
  dasselbe Angebot;
* schon berechnet: eine andere Ausgangsrechnung mit Fracht > 0, auch ein
  Entwurf; stornierte Rechnung und Stornobeleg nicht.
"""
import os
import sys
import threading
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from utils.transport_kombinationen import einzel_label_der_menge  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 60
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
_LAUF = uuid.uuid4().hex[:6]


# ---------------------------------------------------------------------------
# Ohne API: wer zaehlt als derselbe Auftrag
# ---------------------------------------------------------------------------

def test_derselbe_auftrag_ist_die_ab_sonst_das_angebot():
    from routes.helpers.pricing import _auftragsfilter

    assert _auftragsfilter({"id": "ab1", "sales_quote_id": "q1"}) == {"$or": [
        {"order_confirmation_id": "ab1"},
        {"order_confirmation_id": {"$in": [None, ""]}, "sales_quote_id": "q1"}]}
    assert _auftragsfilter({"id": "ab1"}) == {"$or": [{"order_confirmation_id": "ab1"}]}
    # Kein Auftrag, kein Operator aus dem Beleg.
    assert _auftragsfilter({}) is None
    assert _auftragsfilter({"id": {"$ne": None}, "sales_quote_id": ["x"]}) is None


# ---------------------------------------------------------------------------
# Gegen die laufende API: ein Auftrag, zwei Lieferungen
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, direkt_entfernen, sitzung
    d = Testdaten(sitzung(), f"TEST_FrachtEinmal_{_LAUF}")
    d.rechnungen = []
    yield d
    # Rechnungen im Endstand (storniert) loescht die API nicht (CLAUDE.md 5.6a).
    direkt_entfernen("invoices", d.rechnungen)
    direkt_entfernen("invoices", filter_={"notes": {"$regex": f"TEST_FrachtEinmal_{_LAUF}"}})
    d.aufraeumen()


def _ok(r, codes=(200, 201)):
    assert r.status_code in codes, f"{r.status_code} {r.text[:400]}"
    return r.json()


def _zwei_lieferungen(daten, vks=(30.0, 30.0)):
    """Angebot mit zwei Positionen (je 10.000 Stk), Rechner je Position mit
    85 EUR Fracht am Beleg, bestellt, Wareneingang, und **je Position eine
    Fracht** - zwei Lieferungen desselben Auftrags."""
    s = daten.s
    lieferant = daten.lieferant()
    kunde = daten.kunde()
    positionen = [daten.position(daten.artikel(), position_number=i + 1, quantity=10000,
                                 price_per_1000=vk, purchase_price_per_1000=10.0,
                                 supplier_id=lieferant["id"], supplier_name=lieferant["name"])
                  for i, vk in enumerate(vks)]
    angebot = daten.lesen(f"/api/sales-quotes/{daten.angebot(kunde=kunde, positionen=positionen)['id']}")
    kombis = [{"label": einzel_label_der_menge(it, i, it["quantity"]), "gewicht_kg": 50,
               "wert_eur": round(it["quantity"] * it["price_per_1000"] / 1000, 2)}
              for i, it in enumerate(angebot["items"])]
    angebot.update(transport_costs=85.0, transport_provider="Spedition",
                   transport_calculation_data={"country": "de", "results": [], "combinations": kombis,
                                               "combo_selections": {kombis[0]["label"]: {"finalPrice": 85.0}}})
    _ok(s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT))
    vorgang = daten.bestellt(kunde=kunde, angebot=angebot)
    bestellung = vorgang["bestellung"]
    oid = bestellung["id"]
    for i, item in enumerate(bestellung["items"]):
        menge = item["quantity"]
        _ok(s.put(f"{BASE_URL}/api/production-plan/{oid}/items/{i}/delivered-quantity",
                  json={"delivered_quantity": menge}, timeout=TIMEOUT))
        _ok(s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                  json={"items": [{"order_id": oid, "item_index": i, "delivered_quantity": menge}]}))
        _ok(s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                   json={"items": [{"order_id": oid, "item_index": i}]}))
    alle = _ok(s.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT))
    verpackung = [p for p in alle if p.get("purchase_order_id") == oid]
    assert len(verpackung) == 2, verpackung
    frachten = []
    for p in verpackung:
        fracht = _ok(s.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
            "carrier": "Test-Spedition", "customer_id": kunde["id"],
            "customer_name": kunde.get("company"), "packing_item_ids": [p["id"]]}))
        daten.merken(f"/api/registered-freight/{fracht['id']}")
        frachten.append(fracht)
    return {**vorgang, "frachten": frachten}


def _bis_bereit(s, fracht_id):
    for status in ("packed", "labeled", "ready"):
        _ok(s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                  json={"freight_id": fracht_id, "new_status": status}))


def _auto_rechnung(daten, kette, fracht):
    liste = _ok(daten.s.get(f"{BASE_URL}/api/invoices", params={"q": kette["kunde"]["company"]},
                            timeout=TIMEOUT))
    rechnung = next(i for i in liste if i.get("freight_id") == fracht["id"])
    if rechnung["id"] not in daten.rechnungen:
        daten.rechnungen.append(rechnung["id"])
    return daten.lesen(f"/api/invoices/{rechnung['id']}")


def _vorbelegung_ab(daten, kette):
    return _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/"
                           f"{kette['ab']['id']}", timeout=TIMEOUT))


def _vorbelegung_ls(daten, fracht):
    return _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/"
                           f"{fracht['delivery_note_id']}", timeout=TIMEOUT))


@pytest.fixture(scope="module")
def kette(daten):
    return _zwei_lieferungen(daten)


@api
def test_vor_der_ersten_rechnung_schlagen_beide_vorbelegungen_die_fracht_vor(daten, kette):
    for vor in (_vorbelegung_ab(daten, kette), _vorbelegung_ls(daten, kette["frachten"][0])):
        assert vor["transport_costs"] == 85.0
        assert vor["fracht_bereits_berechnet"] is None


@api
def test_rechnung_ohne_auftragsbezug_zaehlt_nicht_und_bleibt(daten, kette):
    """Eine frei angelegte Rechnung desselben Kunden mit Fracht: sie behaelt
    ihren Betrag und sperrt die Fracht des Auftrags nicht."""
    frei = _ok(daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kette["kunde"]["id"], "payment_terms": "net_30",
        "notes": f"TEST_FrachtEinmal_{_LAUF} frei", "transport_costs": 85.0,
        "items": [{"article_name": "Frei", "quantity": 1000, "price_per_1000": 100.0,
                   "total_price": 100.0, "tax_rate": 19.0}]}))
    daten.rechnungen.append(frei["id"])
    assert daten.lesen(f"/api/invoices/{frei['id']}")["transport_costs"] == 85.0
    assert _vorbelegung_ab(daten, kette)["transport_costs"] == 85.0


@api
def test_gleichzeitig_abgeholt_nur_eine_rechnung_mit_fracht(daten, kette):
    for fracht in kette["frachten"]:
        _bis_bereit(daten.s, fracht["id"])
    antworten = []

    def abholen(fracht_id):
        antworten.append(daten.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status",
                                     timeout=TIMEOUT,
                                     json={"freight_id": fracht_id, "new_status": "picked_up"}))

    faeden = [threading.Thread(target=abholen, args=(f["id"],)) for f in kette["frachten"]]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    assert all(r.status_code == 200 for r in antworten), [r.text[:200] for r in antworten]
    rechnungen = [_auto_rechnung(daten, kette, f) for f in kette["frachten"]]
    betraege = sorted(r["transport_costs"] or 0 for r in rechnungen)
    assert betraege == [0, 85.0], betraege
    kette["mit_fracht"] = next(r for r in rechnungen if r["transport_costs"])


@api
def test_danach_schlagen_beide_vorbelegungen_null_vor_mit_hinweis(daten, kette):
    erste = kette["mit_fracht"]
    for vor in (_vorbelegung_ab(daten, kette), _vorbelegung_ls(daten, kette["frachten"][1])):
        assert vor["transport_costs"] == 0
        assert vor["fracht_bereits_berechnet"] == {
            "invoice_id": erste["id"], "invoice_number": erste["invoice_number"], "betrag": 85.0}


@api
def test_storniert_traegt_die_naechste_die_fracht_wieder(daten, kette):
    erste = kette["mit_fracht"]
    storno = _ok(daten.s.post(f"{BASE_URL}/api/invoices/{erste['id']}/storno", timeout=TIMEOUT))
    for schluessel in ("storno_invoice_id", "id"):
        if isinstance(storno.get(schluessel), str):
            daten.rechnungen.append(storno[schluessel])
    vor = _vorbelegung_ab(daten, kette)
    assert vor["transport_costs"] == 85.0 and vor["fracht_bereits_berechnet"] is None


@api
def test_ueber_der_grenze_keine_fracht_und_kein_hinweis(daten):
    """2 x 600 EUR: der Auftrag geht frei Haus - keine Rechnung traegt Fracht."""
    kette = _zwei_lieferungen(daten, vks=(60.0, 60.0))
    _bis_bereit(daten.s, kette["frachten"][0]["id"])
    _ok(daten.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                    json={"freight_id": kette["frachten"][0]["id"], "new_status": "picked_up"}))
    assert _auto_rechnung(daten, kette, kette["frachten"][0])["transport_costs"] == 0
    vor = _vorbelegung_ls(daten, kette["frachten"][1])
    assert vor["transport_costs"] == 0 and vor["fracht_bereits_berechnet"] is None
