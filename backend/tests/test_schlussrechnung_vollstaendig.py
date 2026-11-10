"""
Schlussrechnung und Storno tragen den ganzen Beleg (2026-11-10, CLAUDE.md 5.6a/5.6e).

Vorher:
* ``create-final-invoice`` rechnete ohne die **Fracht** der Vorkasse-Rechnung
  und legte die Schlussrechnung ohne sie an. Der Dialog schickte je Position
  nur Name, Nummer, Beschreibung, Menge, Preis, Betrag und Steuersatz; der
  Server baute daraus die Position neu - **Klischeekosten**, Spezifikation,
  ``quote_position_number`` und Kunden-Artikelnummer waren weg. Vom Belegkopf
  kam nur ``order_confirmation_id`` mit. Die Positionen ohne Dialog trugen
  dieselben IDs wie die Vorkasse.
* Storno und Schlussrechnung hatten keinen ``customer_name`` - die Uebersicht
  sucht darueber und fand beide nicht.
* Der Dialog rechnete seine Summen selbst (Satz 0 wurde 19, ohne Klischee,
  Fracht und Steuerbefreiung). Jetzt kommen sie aus
  ``POST /invoices/{id}/final-invoice-preview``, derselben Rechnung wie das
  Anlegen.

Integrationstest gegen die laufende API; Belege im Endzustand raeumt die API
nicht ab, sie gehen ueber die Datenbank (Marke in ``notes``).
"""
import copy
import io
import os
import re
import uuid

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

MARKE = f"TEST_SCHLUSS_{uuid.uuid4().hex[:8]}"
FARBE = f"test_schluss_{uuid.uuid4().hex[:6]}"
FAKTOR = 3
KLISCHEE = 50.0
FRACHT = 40.0

pytestmark = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


def _mongo():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), MARKE)
    # Farbanzahl mit Klischee-Faktor (Muster: test_cliche_multiplier_api.py).
    vorher = d.s.get(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT).json()
    optionen = copy.deepcopy(vorher.get("color_count_options") or [])
    r = d.s.put(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT, json={
        "color_count_options": optionen + [{
            "value": FARBE, "label": "3-farbig (Test)", "translations": {},
            "cliche_multiplier": FAKTOR, "is_active": True}]})
    assert r.status_code == 200, r.text
    yield d
    d.s.put(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT,
            json={"color_count_options": vorher.get("color_count_options") or []})
    if os.environ.get("MONGO_URL"):
        client, db = _mongo()
        try:
            db.invoices.delete_many({"notes": {"$regex": MARKE}})
        finally:
            client.close()
    d.aufraeumen()


def _vorkasse(daten, kunde=None, *, fracht=FRACHT, mit_vorgang=True):
    """Rechnung mit zwei Positionen (eine mit Klischee und Faktor), Fracht und
    gefuelltem Belegkopf, als Vorkasse ueber den vollen Bruttobetrag vermerkt."""
    s = daten.s
    kunde = kunde or daten.kunde(vat_id="DE811203633")
    kopf = {}
    if mit_vorgang:
        produkt = daten.artikel()
        angebot = daten.angebot(kunde=kunde, positionen=[daten.position(produkt)])
        ab = daten.auftragsbestaetigung(angebot["id"])
        kopf = {
            "order_confirmation_id": ab["id"],
            "order_confirmation_number": ab.get("confirmation_number"),
            "sales_quote_id": angebot["id"], "quote_number": angebot.get("quote_number"),
            "order_number": f"BEST-{MARKE}",
        }
    kopf.update({
        "internal_reference": "Ref 4711", "delivery_note_number": "LS-4711",
        "ordered_by": "Frau Muster", "ordered_date": "2026-10-13",
        "customer_vat_id": "DE811203633", "delivery_terms": "frei Haus",
        "payment_method_text": "Vorkasse", "delivery_address_name": "Lager Nord",
        "delivery_address_street": "Hafenstr. 1", "delivery_address_city": "20457 Hamburg",
        "delivery_address_country": "DE", "foil_weight": "12 kg",
    })
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "customer_name": kunde["company"], "payment_terms": "net_30",
        "notes": f"{MARKE} Vorkasse",
        "transport_costs": fracht, "transport_provider": "Spedition Nord",
        "items": [
            {"article_name": f"{MARKE} Headerbeutel", "article_number": "1234567",
             "quantity": 10000, "price_per_1000": 50, "total_price": 500, "tax_rate": 19,
             "width": 100, "length": 200, "material": "ldpe", "material_thickness": 50,
             "print_sides": "one_sided", "color_count": FARBE, "cliche_costs": KLISCHEE,
             "customer_article_number": "KD-77", "quote_position_number": 1},
            {"article_name": f"{MARKE} Flachbeutel", "quantity": 5000, "price_per_1000": 40,
             "total_price": 200, "tax_rate": 19, "width": 80, "length": 120,
             "quote_position_number": 2},
        ],
        **kopf,
    })
    assert r.status_code == 200, r.text
    rechnung = r.json()
    brutto = daten.lesen(f"/api/invoices/{rechnung['id']}")["gross_total"]
    r = s.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse", timeout=TIMEOUT,
               json={"vorkasse_amount": brutto, "vorkasse_paid_date": "2026-10-20"})
    assert r.status_code == 200, r.text
    return {"kunde": kunde, "rechnung": daten.lesen(f"/api/invoices/{rechnung['id']}"),
            "brutto": brutto, "kopf": kopf}


def _schluss(daten, rid, **rumpf):
    rumpf.setdefault("notes", f"{MARKE} Schlussrechnung")
    r = daten.s.post(f"{BASE_URL}/api/invoices/{rid}/create-final-invoice", json=rumpf,
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _vorschau(daten, rid, **rumpf):
    r = daten.s.post(f"{BASE_URL}/api/invoices/{rid}/final-invoice-preview", json=rumpf,
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Ohne final_items: alles von der Vorkasse
# ---------------------------------------------------------------------------

def test_schlussrechnung_traegt_fracht_klischee_und_belegkopf(daten):
    v = _vorkasse(daten)
    vk = v["rechnung"]
    # Klischee mit Faktor im Bruttobetrag der Vorkasse: 500 + 200 + 50*3 + 40 netto.
    assert vk["net_total"] == pytest.approx(500 + 200 + KLISCHEE * FAKTOR + FRACHT)

    ergebnis = _schluss(daten, vk["id"])
    assert ergebnis["difference"] == 0 and ergebnis["difference_label"] == "Ausgeglichen"
    assert ergebnis["final_amount"] == pytest.approx(v["brutto"])

    schluss = daten.lesen(f"/api/invoices/{ergebnis['invoice_id']}")
    assert schluss["gross_total"] == pytest.approx(vk["gross_total"])
    assert schluss["transport_costs"] == FRACHT
    assert schluss["transport_provider"] == "Spedition Nord"
    kopf = schluss["items"][0]
    assert kopf["cliche_costs"] == KLISCHEE and kopf["color_count"] == FARBE
    assert kopf["quote_position_number"] == 1 and kopf["customer_article_number"] == "KD-77"
    assert kopf["width"] == 100 and kopf["material"] == "ldpe"
    # Neue Positions-IDs: zwei Belege tragen nie dieselben (CLAUDE.md 5.1b).
    assert not {i["id"] for i in schluss["items"]} & {i["id"] for i in vk["items"]}

    for feld, wert in v["kopf"].items():
        if feld == "ordered_date":
            assert schluss[feld].startswith("2026-10-13"), schluss[feld]
        else:
            assert schluss[feld] == wert, feld
    assert schluss["customer_name"] == v["kunde"]["company"]
    assert schluss["freight_id"] is None and schluss.get("delivery_note_id") is None
    assert schluss["vorkasse_difference"] == 0


def test_schlussrechnung_pdf_zeigt_fracht_und_klischee(daten):
    v = _vorkasse(daten)
    ergebnis = _schluss(daten, v["rechnung"]["id"])
    r = daten.s.get(f"{BASE_URL}/api/invoices/{ergebnis['invoice_id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.headers["content-type"] == "application/pdf"
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(seite.extract_text() or ""
                    for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    assert "Frachtkosten" in text and "Spedition Nord" in text
    assert "Klischeekosten pro Farbe" in text
    kompakt = re.sub(r"\s+", "", text)
    assert "Endbetrag" in kompakt


# ---------------------------------------------------------------------------
# Mit final_items wie der Dialog sie schickt
# ---------------------------------------------------------------------------

def test_dialog_positionen_behalten_spezifikation(daten):
    v = _vorkasse(daten)
    vk = v["rechnung"]
    erste, zweite = vk["items"]
    final_items = [
        {"id": erste["id"], "article_name": erste["article_name"],
         "article_number": erste["article_number"], "description": erste["description"],
         "quantity": 12000, "price_per_1000": 50, "total_price": 600, "tax_rate": 19},
        {"id": zweite["id"], "article_name": zweite["article_name"],
         "quantity": 5000, "price_per_1000": 44, "total_price": 220, "tax_rate": 19},
    ]
    vorschau = _vorschau(daten, vk["id"], final_items=final_items)
    ergebnis = _schluss(daten, vk["id"], final_items=final_items)
    schluss = daten.lesen(f"/api/invoices/{ergebnis['invoice_id']}")

    pos = {i["quote_position_number"]: i for i in schluss["items"]}
    assert pos[1]["quantity"] == 12000 and pos[1]["total_price"] == 600
    assert pos[1]["cliche_costs"] == KLISCHEE and pos[1]["color_count"] == FARBE
    assert pos[1]["customer_article_number"] == "KD-77" and pos[1]["width"] == 100
    assert pos[2]["price_per_1000"] == 44 and pos[2]["width"] == 80

    # Vergleich gegen den Server, nicht gegen eine eigene 1,19-Rechnung.
    assert ergebnis["final_amount"] == pytest.approx(schluss["gross_total"])
    assert ergebnis["difference"] == pytest.approx(round(schluss["gross_total"] - v["brutto"], 2))
    assert ergebnis["difference_label"] == "Nachzahlung"
    # Vorschau == Anlegen
    assert vorschau["gross_total"] == pytest.approx(schluss["gross_total"])
    assert vorschau["net_total"] == pytest.approx(schluss["net_total"])
    assert vorschau["tax_total"] == pytest.approx(schluss["tax_total"])
    assert vorschau["difference"] == ergebnis["difference"]
    assert vorschau["difference_label"] == ergebnis["difference_label"]
    assert vorschau["transport_costs"] == FRACHT
    assert vorschau["cliche_total"] == pytest.approx(KLISCHEE * FAKTOR)
    assert vorschau["goods_total"] == pytest.approx(600 + 220)
    assert vorschau["vorkasse_amount"] == pytest.approx(v["brutto"])


def test_altaufrufer_ohne_id_gilt_wie_geschickt(daten):
    v = _vorkasse(daten, fracht=None)
    vk = v["rechnung"]
    ergebnis = _schluss(daten, vk["id"], final_items=[
        {"article_name": f"{MARKE} frei", "quantity": 2000, "price_per_1000": 100,
         "total_price": 200, "tax_rate": 19}])
    schluss = daten.lesen(f"/api/invoices/{ergebnis['invoice_id']}")
    assert len(schluss["items"]) == 1
    item = schluss["items"][0]
    assert item["article_name"] == f"{MARKE} frei" and item["cliche_costs"] is None
    assert item["width"] is None
    assert schluss["gross_total"] == pytest.approx(238.0)
    assert ergebnis["final_amount"] == pytest.approx(238.0)

    # Unbekannte ID ebenso; negative Menge ist ein 422.
    v2 = _vorkasse(daten, fracht=None, mit_vorgang=False)
    r = daten.s.post(f"{BASE_URL}/api/invoices/{v2['rechnung']['id']}/final-invoice-preview",
                     timeout=TIMEOUT, json={"final_items": [
                         {"id": "gibt-es-nicht", "article_name": "x", "quantity": 1000,
                          "price_per_1000": 10, "total_price": 10, "tax_rate": 19}]})
    assert r.status_code == 200, r.text
    assert r.json()["gross_total"] == pytest.approx(11.9)
    r = daten.s.post(f"{BASE_URL}/api/invoices/{v2['rechnung']['id']}/final-invoice-preview",
                     timeout=TIMEOUT, json={"final_items": [
                         {"article_name": "x", "quantity": -1000, "price_per_1000": 10,
                          "tax_rate": 19}]})
    assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# Vorschau
# ---------------------------------------------------------------------------

def _nummer(rechnungsnummer: str) -> int:
    return int(rechnungsnummer.rsplit("-", 1)[-1])


def test_vorschau_schreibt_nichts_und_zieht_keine_nummer(daten):
    v = _vorkasse(daten)
    vk = v["rechnung"]
    vorher = daten.lesen(f"/api/invoices/{vk['id']}")
    for _ in range(2):
        vorschau = _vorschau(daten, vk["id"])
        assert vorschau["difference"] == 0 and vorschau["difference_label"] == "Ausgeglichen"
    nachher = daten.lesen(f"/api/invoices/{vk['id']}")
    assert nachher["vorkasse_invoice_id"] is None
    assert nachher["updated_at"] == vorher["updated_at"]

    # Lueckenlos: die Schlussrechnung bekommt die Nummer direkt nach der
    # zuletzt vergebenen (der Vorkasse-Rechnung dieses Tests).
    ergebnis = _schluss(daten, vk["id"])
    assert _nummer(ergebnis["invoice_number"]) == _nummer(vk["invoice_number"]) + 1

    # Danach gibt es sie: die Vorschau sagt 409 wie das Anlegen.
    r = daten.s.post(f"{BASE_URL}/api/invoices/{vk['id']}/final-invoice-preview", json={},
                     timeout=TIMEOUT)
    assert r.status_code == 409, r.text


def test_vorschau_absagen(daten):
    r = daten.s.post(f"{BASE_URL}/api/invoices/gibt-es-nicht/final-invoice-preview", json={},
                     timeout=TIMEOUT)
    assert r.status_code == 404
    kunde = daten.kunde()
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "notes": f"{MARKE} keine VK",
        "items": [{"article_name": "x", "quantity": 1000, "price_per_1000": 10}]})
    assert r.status_code == 200, r.text
    daten.merken(f"/api/invoices/{r.json()['id']}")
    r = daten.s.post(f"{BASE_URL}/api/invoices/{r.json()['id']}/final-invoice-preview",
                     json={}, timeout=TIMEOUT)
    assert r.status_code == 400


def test_vorschau_steuerfreier_kunde(daten):
    kunde = daten.kunde(
        is_vat_free=True, vat_id="ATU12345678",
        billing_address={"address_type": "billing", "street": "Hauptplatz 1",
                         "postal_code": "8010", "city": "Graz", "country": "AT"})
    v = _vorkasse(daten, kunde=kunde, mit_vorgang=False)
    vorschau = _vorschau(daten, v["rechnung"]["id"])
    assert vorschau["tax_total"] == 0
    assert vorschau["gross_total"] == pytest.approx(vorschau["net_total"])
    assert vorschau["gross_total"] == pytest.approx(v["brutto"])
    assert vorschau["difference_label"] == "Ausgeglichen"


# ---------------------------------------------------------------------------
# Kundenname an Storno und Schlussrechnung
# ---------------------------------------------------------------------------

def test_storno_und_schlussrechnung_sind_ueber_den_kunden_auffindbar(daten):
    zusatz = uuid.uuid4().hex[:6]
    kunde = daten.kunde(company=f"{MARKE} Suchkunde {zusatz}")
    # Vorkasse mit Vorgang -> Schlussrechnung
    v = _vorkasse(daten, kunde=kunde)
    schluss = _schluss(daten, v["rechnung"]["id"])
    # Eine zweite Rechnung desselben Kunden -> Storno. Ohne `customer_name` am
    # Original (Altbestand): der Storno nimmt den Namen dann aus dem Stamm.
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "notes": f"{MARKE} fuer Storno",
        "order_confirmation_id": v["kopf"]["order_confirmation_id"],
        "order_confirmation_number": v["kopf"]["order_confirmation_number"],
        "sales_quote_id": v["kopf"]["sales_quote_id"], "quote_number": v["kopf"]["quote_number"],
        "order_number": v["kopf"]["order_number"],
        "items": [{"article_name": "x", "quantity": 1000, "price_per_1000": 10}]})
    assert r.status_code == 200, r.text
    original = r.json()
    assert original["customer_name"] is None
    r = daten.s.post(f"{BASE_URL}/api/invoices/{original['id']}/storno", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    storno = daten.lesen(f"/api/invoices/{r.json()['id']}")
    # Die Storno-Notiz traegt die Marke nicht; fuers Aufraeumen nachtragen.
    if os.environ.get("MONGO_URL"):
        client, db = _mongo()
        try:
            db.invoices.update_one({"id": storno["id"]},
                                   {"$set": {"notes": f"{storno['notes']} {MARKE}"}})
        finally:
            client.close()

    assert storno["customer_name"] == kunde["company"]
    for feld in ("order_confirmation_number", "sales_quote_id", "quote_number", "order_number"):
        assert storno[feld] == v["kopf"][feld], feld
    assert storno["freight_id"] is None

    treffer = daten.s.get(f"{BASE_URL}/api/invoices", timeout=TIMEOUT,
                          params={"q": f"Suchkunde {zusatz}"}).json()
    nummern = {t["invoice_number"] for t in treffer}
    assert schluss["invoice_number"] in nummern
    assert storno["invoice_number"] in nummern
