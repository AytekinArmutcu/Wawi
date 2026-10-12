"""
Projektnummer auch im Einkauf (2026-10-13, CLAUDE.md 5.3 und 5.14).

Der Vorgangsstand haengt an der Projektnummer. Bis 2026-10-13 vergab sie nur
der Verkauf: eine direkt angelegte Einkaufsanfrage und die Schnellanlage
`POST /purchase-orders/quick-create` (Produktionsplan, "Nachbestellen" aus dem
Lagerbestand) blieben ohne, und Angebot wie Bestellung aus einer solchen
Anfrage erbten das `None`.

Gegen die laufende API (CLAUDE.md 8), Daten ueber `_testdaten`. Der
Altbestand-Fall entfernt die Nummer direkt in der Datenbank
(`MONGO_URL`/`DB_NAME` wie das Backend).
"""
import os
import re

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, bestellungen_direkt_entfernen, sitzung

MARKE = "TEST_Projektnummer_Einkauf"
FORMAT = re.compile(r"^PRJ-\d{4}-\d{5}$")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    d = Testdaten(sitzung(), MARKE)
    d.bestellungen = []
    yield d
    # Erst die Bestellungen, dann der Rest - sonst hingen an Produkt und
    # Lieferant noch Belege, und der Lieferant bliebe nur gesperrt (5.12a).
    bestellungen_direkt_entfernen(d.bestellungen)
    d.aufraeumen()


@pytest.fixture(scope="module")
def db():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("MONGO_URL nicht gesetzt - Altbestand laesst sich nicht nachstellen")
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=3000)
    yield client[os.environ.get("DB_NAME", "business_central")]
    client.close()


@pytest.fixture(scope="module")
def lieferant(daten):
    return daten.lieferant()


@pytest.fixture(scope="module")
def lager(daten):
    r = daten.s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["warehouse_customer"]


def _projekt(daten, pfad) -> str:
    return daten.lesen(pfad).get("project_number")


def _schnellanlage(daten, kunde_id, lieferant, artikel, **felder):
    """So ruft `useStockData.reorder` die Schnellanlage (Lager-Kunde, Entwurf)."""
    daten_rumpf = {
        "customer_id": kunde_id, "supplier_id": lieferant["id"],
        "delivery_week": 50, "delivery_year": 2026, "status_target": "draft",
        "items": [{"position_number": 1, "article_id": artikel["id"],
                   "article_name": artikel["name"], "quantity": 10000,
                   "purchase_price_per_1000": 40.0, "sales_price_per_1000": 0,
                   "material": "pe", "material_thickness": 50, "width": 100, "length": 200}],
    }
    daten_rumpf.update(felder)
    return daten.s.post(f"{BASE_URL}/api/purchase-orders/quick-create",
                        json=daten_rumpf, timeout=TIMEOUT)


def _bestellung_merken(daten, antwort) -> dict:
    assert antwort.status_code in (200, 201), antwort.text
    body = antwort.json()
    if body.get("sales_quote_id"):
        daten.merken(f"/api/sales-quotes/{body['sales_quote_id']}")
    daten.merken(f"/api/purchase-orders/{body['order_id']}")
    daten.bestellungen.append(body["order_id"])
    return body


# ------------------------------------------------------- Einkaufsanfrage

def test_direkte_einkaufsanfrage_hat_eine_projektnummer(daten):
    ea = daten.einkaufsanfrage()
    assert FORMAT.match(ea.get("project_number") or ""), ea.get("project_number")
    # Auch gespeichert, nicht nur in der Antwort.
    assert _projekt(daten, f"/api/purchase-inquiries/{ea['id']}") == ea["project_number"]


def test_zwei_anfragen_zwei_vorgaenge(daten):
    kunde = daten.kunde()
    a, b = daten.einkaufsanfrage(kunde=kunde), daten.einkaufsanfrage(kunde=kunde)
    assert a["project_number"] != b["project_number"]


def test_anfrage_mit_verkaufsanfrage_uebernimmt_deren_nummer(daten):
    va = daten.verkaufsanfrage()
    ea = daten.einkaufsanfrage(sales_inquiry_id=va["id"])
    assert ea["project_number"] == va["project_number"]


def test_mitgeschickte_nummer_bleibt(daten):
    vorgabe = daten.einkaufsanfrage()["project_number"]
    ea = daten.einkaufsanfrage(project_number=vorgabe)
    assert ea["project_number"] == vorgabe


def test_aus_der_verkaufsanfrage_erbt_die_einkaufsanfrage(daten):
    """`sales.py::convert-to-purchase` legt selbst an - die Nummer kommt mit."""
    lieferant = daten.lieferant()
    va = daten.verkaufsanfrage(positionen=[daten.position(
        daten.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    r = daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                     json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    ea_id = r.json().get("purchase_inquiry_id") or r.json().get("id")
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    assert _projekt(daten, f"/api/purchase-inquiries/{ea_id}") == va["project_number"]


def test_einkaufsanfrage_zum_angebot_teilt_die_nummer(daten, lieferant):
    ea = daten.einkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=10000, variants=daten.varianten(lieferant),
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote",
                     json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    assert _projekt(daten, f"/api/sales-quotes/{r.json()['quote_id']}") == ea["project_number"]


# ------------------------------------------------------- Altbestand

def test_anfrage_ohne_nummer_bekommt_eine_beim_angebot(daten, db, lieferant):
    ea = daten.einkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=10000, variants=daten.varianten(lieferant),
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    # So sah eine Anfrage vor dem 2026-10-13 aus.
    db.purchase_inquiries.update_one({"id": ea["id"]}, {"$unset": {"project_number": ""}})
    assert _projekt(daten, f"/api/purchase-inquiries/{ea['id']}") is None

    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote",
                     json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    nummer = _projekt(daten, f"/api/sales-quotes/{r.json()['quote_id']}")
    assert FORMAT.match(nummer or ""), nummer
    assert nummer != ea["project_number"], "eine neue Nummer, nicht die entfernte"
    # Nachgetragen: Anfrage und Angebot bilden denselben Vorgang.
    assert _projekt(daten, f"/api/purchase-inquiries/{ea['id']}") == nummer


def test_lageranfrage_ohne_nummer_bekommt_eine_bei_der_bestellung(daten, db, lieferant, lager):
    ea = daten.einkaufsanfrage(kunde=lager, positionen=[daten.position(
        daten.artikel(), purchase_price_per_1000=40.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    db.purchase_inquiries.update_one({"id": ea["id"]}, {"$set": {"project_number": ""}})

    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-order",
                     json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    order_id = r.json()["order_id"]
    daten.merken(f"/api/purchase-orders/{order_id}")
    daten.bestellungen.append(order_id)
    nummer = _projekt(daten, f"/api/purchase-orders/{order_id}")
    assert FORMAT.match(nummer or ""), nummer
    assert _projekt(daten, f"/api/purchase-inquiries/{ea['id']}") == nummer


# ------------------------------------------------------- Schnellanlage

def test_nachbestellen_aufs_lager_hat_eine_projektnummer(daten, lieferant, lager):
    body = _bestellung_merken(daten, _schnellanlage(daten, lager["id"], lieferant, daten.artikel()))
    nummer = _projekt(daten, f"/api/purchase-orders/{body['order_id']}")
    assert FORMAT.match(nummer or ""), nummer


def test_schnellanlage_mit_schattenangebot_teilt_die_nummer(daten, lieferant):
    kunde = daten.kunde()
    body = _bestellung_merken(daten, _schnellanlage(
        daten, kunde["id"], lieferant, daten.artikel(), create_sales_quote=True))
    bestellung = _projekt(daten, f"/api/purchase-orders/{body['order_id']}")
    angebot = _projekt(daten, f"/api/sales-quotes/{body['sales_quote_id']}")
    assert FORMAT.match(bestellung or ""), bestellung
    assert angebot == bestellung


def test_zwei_schnellanlagen_zwei_vorgaenge(daten, lieferant, lager):
    a = _bestellung_merken(daten, _schnellanlage(daten, lager["id"], lieferant, daten.artikel()))
    b = _bestellung_merken(daten, _schnellanlage(daten, lager["id"], lieferant, daten.artikel()))
    assert (_projekt(daten, f"/api/purchase-orders/{a['order_id']}")
            != _projekt(daten, f"/api/purchase-orders/{b['order_id']}"))


def test_schnellanlage_uebernimmt_eine_mitgeschickte_nummer(daten, lieferant, lager):
    vorgabe = daten.einkaufsanfrage()["project_number"]
    body = _bestellung_merken(daten, _schnellanlage(
        daten, lager["id"], lieferant, daten.artikel(), project_number=vorgabe))
    assert _projekt(daten, f"/api/purchase-orders/{body['order_id']}") == vorgabe


def test_schnellanlage_nimmt_keinen_operator_als_nummer(daten, lieferant, lager):
    r = _schnellanlage(daten, lager["id"], lieferant, daten.artikel(),
                       project_number={"$ne": None})
    assert r.status_code == 422, r.text
