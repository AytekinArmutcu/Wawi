"""
Status sind keine freien Texte, und Bestand wechselt ihn nicht per PUT (AUDIT.md #78).

`PackingItemUpdate.status`, `PurchaseOrderUpdate.status`,
`RegisteredFreightUpdate.status` und `DeliveryNoteUpdate.status` waren
`Optional[str]`, die AB pruefte gar nichts:

* `PUT /packing-items/{id} {"status": "versendet"}` auf Lagerware - die Menge
  verschwand ohne Bewegung aus dem Bestand; `"offen"` holte versendete Ware
  zurueck;
* an der Bestellung hob `"cancelled"` die Doppelbestell-Sperre auf,
  `"merged"` ohne `merged_into` liess sie aus allen Filtern fallen;
* jeder unbekannte Text (`"verpackt"`) liess den Beleg aus Zaehlung und Filter
  fallen.

Integrationstest gegen die laufende API.
"""
import os
import uuid

import pytest
import requests

from _testdaten import artikelnummer, nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
BESTAND = 10000


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def bag(session):
    ids = {"packing-items": [], "stock-articles": [], "order-confirmations": [],
           "purchase-orders": [], "sales-quotes": [], "delivery-notes": [],
           "registered-freight": [], "articles": [], "customers": [], "suppliers": []}
    yield ids
    for pfad, liste in ids.items():
        for x in liste:
            nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{x}", timeout=TIMEOUT), f"/api/{pfad}/{x}")


@pytest.fixture(scope="module")
def stamm(session, bag):
    tag = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"STATUS78_{tag}", "first_name": "Status", "last_name": "Test"}).json()
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "name": f"STATUS78_L_{tag}"}).json()
    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"STATUS78_A_{tag}", "article_type": "stock_item",
        "variants": [{"id": str(uuid.uuid4()), "article_number_7": artikelnummer("8"),
                      "material": "PE", "width": 100.0, "length": 200.0}]}).json()["article"]
    bag["customers"].append(kunde["id"])
    bag["suppliers"].append(lieferant["id"])
    bag["articles"].append(artikel["id"])
    return {"kunde": kunde, "lieferant": lieferant, "artikel": artikel}


def _lagerposition(session, stamm, bag) -> dict:
    artikel = stamm["artikel"]
    r = session.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
        "article_id": artikel["id"], "variant_id": artikel["variants"][0]["id"],
        "price_per_1000": 50.0, "min_stock": 0, "initial_quantity": BESTAND})
    assert r.status_code == 200, r.text
    bag["stock-articles"].append(r.json()["id"])
    alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT).json()
    los = next(p for p in alle if p.get("article_id") == artikel["id"])
    bag["packing-items"].append(los["id"])
    return los


def _bestand(session, article_id) -> int:
    body = session.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT).json()
    zeile = next((i for i in body["items"] if i["article_id"] == article_id), None)
    return int((zeile or {}).get("offen") or 0)


# ---------------------------------------------------------------------------
# Pickliste / Lagerbestand
# ---------------------------------------------------------------------------

def test_lagerware_verschwindet_nicht_per_put(session, stamm, bag):
    """Der Kern des Befunds."""
    los = _lagerposition(session, stamm, bag)
    assert _bestand(session, stamm["artikel"]["id"]) == BESTAND

    r = session.put(f"{BASE_URL}/api/packing-items/{los['id']}", json={"status": "versendet"},
                    timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert _bestand(session, stamm["artikel"]["id"]) == BESTAND


def test_speichern_mit_unveraendertem_status_bleibt_erlaubt(session, stamm, bag):
    """Die Pickliste schickt den Status beim Speichern immer mit."""
    los = next(p for p in session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                                      timeout=TIMEOUT).json()
               if p["id"] in bag["packing-items"])
    r = session.put(f"{BASE_URL}/api/packing-items/{los['id']}", timeout=TIMEOUT,
                    json={"status": los["status"], "notes": "nur eine Notiz"})
    assert r.status_code == 200, r.text
    assert r.json()["notes"] == "nur eine Notiz"


def test_unbekannter_status_der_position_ist_ein_422(session, bag):
    pid = bag["packing-items"][0]
    r = session.put(f"{BASE_URL}/api/packing-items/{pid}", json={"status": "verpackt"},
                    timeout=TIMEOUT)
    assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# Bestellung
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def bestellung(session, stamm, bag):
    r = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": stamm["kunde"]["id"], "supplier_id": stamm["lieferant"]["id"],
        "status_target": "draft",
        "items": [{"article_id": f"art-{uuid.uuid4().hex[:8]}", "article_name": "STATUS78",
                   "quantity": 1000, "purchase_price_per_1000": 10, "sales_price_per_1000": 20}]})
    assert r.status_code == 200, r.text
    bag["purchase-orders"].append(r.json()["order_id"])
    return r.json()["order_id"]


@pytest.mark.parametrize("status", ["merged", "cancelled"])
def test_bestellung_wird_nicht_per_formular_zusammengefuehrt_oder_storniert(session, bestellung, status):
    r = session.put(f"{BASE_URL}/api/purchase-orders/{bestellung}", json={"status": status},
                    timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert session.get(f"{BASE_URL}/api/purchase-orders/{bestellung}",
                       timeout=TIMEOUT).json()["status"] == "draft"


def test_bestellung_nimmt_die_status_der_detailseite(session, bestellung):
    """Die Auswahl der Detailseite bleibt, was sie war."""
    r = session.put(f"{BASE_URL}/api/purchase-orders/{bestellung}", json={"status": "pending"},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_unbekannter_status_der_bestellung_ist_ein_422(session, bestellung):
    r = session.put(f"{BASE_URL}/api/purchase-orders/{bestellung}", json={"status": "irgendwas"},
                    timeout=TIMEOUT)
    assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# Fracht, Lieferschein, Auftragsbestaetigung: nur bekannte Werte
# ---------------------------------------------------------------------------

def test_fracht_nimmt_nur_bekannte_status(session, stamm, bag):
    r = session.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Test", "customer_name": stamm["kunde"]["company"], "packing_item_ids": [],
        "skip_auto_delivery_note": True})
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    bag["registered-freight"].append(fid)
    assert session.put(f"{BASE_URL}/api/registered-freight/{fid}", json={"status": "irgendwas"},
                       timeout=TIMEOUT).status_code == 422
    assert session.put(f"{BASE_URL}/api/registered-freight/{fid}", json={"status": "abgeholt"},
                       timeout=TIMEOUT).status_code == 200


def test_lieferschein_nimmt_nur_bekannte_status(session, bag):
    r = session.post(f"{BASE_URL}/api/delivery-notes", timeout=TIMEOUT, json={
        "customer_name": "STATUS78", "recipient_name": "Empfaenger",
        "items": [{"position_number": 1, "article_name": "x", "quantity": 1}]})
    assert r.status_code == 200, r.text
    nid = r.json()["id"]
    bag["delivery-notes"].append(nid)
    assert session.put(f"{BASE_URL}/api/delivery-notes/{nid}", json={"status": "irgendwas"},
                       timeout=TIMEOUT).status_code == 422
    assert session.put(f"{BASE_URL}/api/delivery-notes/{nid}", json={"status": "erstellt"},
                       timeout=TIMEOUT).status_code == 200


def test_ab_nimmt_nur_bekannte_status(session, stamm, bag):
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": stamm["kunde"]["id"], "customer_name": stamm["kunde"]["company"],
        "items": [{"position_number": 1, "article_id": stamm["artikel"]["id"],
                   "article_name": "STATUS78", "quantity": 1000, "price_per_1000": 20.0,
                   "staffed_prices": [{"quantity": 1000}]}]})
    assert r.status_code in (200, 201), r.text
    qid = r.json().get("id") or r.json()["quote_id"]
    bag["sales-quotes"].append(qid)
    assert session.post(f"{BASE_URL}/api/sales-quotes/{qid}/approve", timeout=TIMEOUT).status_code == 200
    r = session.post(f"{BASE_URL}/api/sales-quotes/{qid}/convert-to-confirmation", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ab = r.json()["confirmation_id"]
    bag["order-confirmations"].append(ab)

    assert session.put(f"{BASE_URL}/api/order-confirmations/{ab}", json={"status": "irgendwas"},
                       timeout=TIMEOUT).status_code == 422
    assert session.put(f"{BASE_URL}/api/order-confirmations/{ab}", json={"status": "sent"},
                       timeout=TIMEOUT).status_code == 200
