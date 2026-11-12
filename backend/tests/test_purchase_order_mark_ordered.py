"""Tests für „Bestellt" auf der Bestellung (`PUT /purchase-orders/{id}`).

Die Detailseite setzt den Status seit 2026-08-19 über einen eigenen Knopf; das
Bestell-PDF gibt es erst danach. Der Statuswechsel zieht die Auftragsbestätigung
nach sich — und genau dafür prüft der Server, ob das verknüpfte Angebot
freigegeben ist.

Geprüft wird vor allem, dass diese Prüfung **vor** dem Schreiben greift: vorher
stand die Bestellung nach dem 400 trotzdem auf „bestellt", ohne dass es eine AB
gab, und ein zweiter Versuch lief ins Leere, weil der Status schon passte.

**Es wird nie `send-email` aufgerufen** — Resend verschickt mit gültigem Key
echte Mails. Aufgeräumt wird nur über die selbst gesammelten IDs.
"""
import os
import uuid

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen, api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
TIMEOUT = 20


@pytest.fixture(scope="module")
def headers():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}",
            "Content-Type": "application/json"}


@pytest.fixture
def scenario(headers, request):
    """Produkt, Kunde und ein vorhandener Lieferant — plus Aufräumer.

    Die Kundennummer wird explizit gesetzt: eine gezogene `K-`-Nummer risse beim
    Löschen eine Lücke im Nummernkreis und ließe nachfolgende Tests an einem
    Duplicate-Key scheitern. Der Lieferant wird **nicht** angelegt, sondern der
    erste vorhandene benutzt — aus demselben Grund.
    """
    tag = uuid.uuid4().hex[:8]
    bag = {"confirmations": [], "orders": [], "quotes": [], "articles": [], "customers": []}

    def _cleanup():
        for cid in bag["confirmations"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/order-confirmations/{cid}", headers=headers, timeout=TIMEOUT), "order_confirmations", cid)
        for oid in bag["orders"]:
            requests.delete(f"{BASE_URL}/api/purchase-orders/{oid}", headers=headers, timeout=TIMEOUT)
        bestellungen_direkt_entfernen(bag["orders"])
        for qid in bag["quotes"]:
            requests.delete(f"{BASE_URL}/api/sales-quotes/{qid}", headers=headers, timeout=TIMEOUT)
        for cid in bag["customers"]:
            requests.delete(f"{BASE_URL}/api/customers/{cid}", headers=headers, timeout=TIMEOUT)
        for aid in bag["articles"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{aid}", headers=headers, timeout=TIMEOUT), "articles", aid)

    request.addfinalizer(_cleanup)

    suppliers = requests.get(f"{BASE_URL}/api/suppliers", headers=headers, timeout=TIMEOUT).json()
    if not suppliers:
        pytest.skip("Kein Lieferant vorhanden")

    r = requests.post(f"{BASE_URL}/api/articles",
                      json={"name": f"ZZ-Test Bestellt {tag}", "variants": []},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    article = r.json()["article"]
    bag["articles"].append(article["id"])

    r = requests.post(f"{BASE_URL}/api/customers",
                      json={"company": f"ZZ-Test Kunde {tag}", "customer_number": f"TMP-{tag}",
                            "customer_type": "kunde", "first_name": "Test", "last_name": f"Kunde {tag}"},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    customer = r.json()
    bag["customers"].append(customer["id"])

    return {"article": article, "customer": customer, "supplier": suppliers[0],
            "bag": bag, "tag": tag}


def _quick_create(scenario, headers, *, with_quote):
    """Bestellung als Entwurf, wahlweise mit Schatten-Angebot."""
    article = scenario["article"]
    payload = {
        "customer_id": scenario["customer"]["id"],
        "supplier_id": scenario["supplier"]["id"],
        "status_target": "draft",
        "create_sales_quote": with_quote,
        "items": [{
            "article_id": article["id"],
            "article_name": article["name"],
            "quantity": 5000,
            "purchase_price_per_1000": 30.0,
            "sales_price_per_1000": 50.0,
            "width": 100, "length": 200,
        }],
    }
    r = requests.post(f"{BASE_URL}/api/purchase-orders/quick-create",
                      json=payload, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    res = r.json()
    scenario["bag"]["orders"].append(res["order_id"])
    if res.get("sales_quote_id"):
        scenario["bag"]["quotes"].append(res["sales_quote_id"])
    return res


def _order(order_id, headers):
    r = requests.get(f"{BASE_URL}/api/purchase-orders/{order_id}", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _set_ordered(order_id, headers):
    return requests.put(f"{BASE_URL}/api/purchase-orders/{order_id}",
                        json={"status": "ordered"}, headers=headers, timeout=TIMEOUT)


def test_bestellt_setzt_status_und_erzeugt_ab(scenario, headers):
    """Der Normalfall hinter dem Knopf: Status wechselt, die AB entsteht."""
    res = _quick_create(scenario, headers, with_quote=False)

    r = _set_ordered(res["order_id"], headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ordered"
    assert _order(res["order_id"], headers)["status"] == "ordered"

    confirmations = requests.get(f"{BASE_URL}/api/order-confirmations",
                                 headers=headers, timeout=TIMEOUT).json()
    passend = [c for c in confirmations if c.get("purchase_order_id") == res["order_id"]]
    assert passend, "Auftragsbestätigung fehlt"
    scenario["bag"]["confirmations"].append(passend[0]["id"])


def test_nicht_freigegebenes_angebot_laesst_den_status_stehen(scenario, headers):
    """Die Regression: nach dem 400 muss die Bestellung Entwurf bleiben.

    Sonst behauptete sie „bestellt", ohne dass es eine AB gäbe — und ein zweiter
    Versuch nach der Freigabe täte gar nichts mehr.
    """
    res = _quick_create(scenario, headers, with_quote=True)
    quote_id = res["sales_quote_id"]

    # Das Schatten-Angebot ist freigegeben; für den Test wird es zurückgesetzt.
    r = requests.put(f"{BASE_URL}/api/sales-quotes/{quote_id}",
                     json={"status": "draft", "approved": False},
                     headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    r = _set_ordered(res["order_id"], headers)
    assert r.status_code == 400, r.text
    assert "freigegeben" in r.json().get("detail", "")

    assert _order(res["order_id"], headers)["status"] == "draft"

    confirmations = requests.get(f"{BASE_URL}/api/order-confirmations",
                                 headers=headers, timeout=TIMEOUT).json()
    assert not [c for c in confirmations if c.get("purchase_order_id") == res["order_id"]]


def test_nach_der_freigabe_greift_bestellt_doch(scenario, headers):
    """Gegenprobe: derselbe Aufruf gelingt, sobald das Angebot freigegeben ist."""
    res = _quick_create(scenario, headers, with_quote=True)
    quote_id = res["sales_quote_id"]

    requests.put(f"{BASE_URL}/api/sales-quotes/{quote_id}",
                 json={"status": "draft", "approved": False}, headers=headers, timeout=TIMEOUT)
    assert _set_ordered(res["order_id"], headers).status_code == 400

    # Freigabe nur noch ueber den eigenen Endpunkt (AUDIT.md #4).
    requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                  headers=headers, timeout=TIMEOUT)
    r = _set_ordered(res["order_id"], headers)
    assert r.status_code == 200, r.text
    assert _order(res["order_id"], headers)["status"] == "ordered"

    confirmations = requests.get(f"{BASE_URL}/api/order-confirmations",
                                 headers=headers, timeout=TIMEOUT).json()
    passend = [c for c in confirmations if c.get("purchase_order_id") == res["order_id"]]
    assert passend, "Auftragsbestätigung fehlt nach der Freigabe"
    scenario["bag"]["confirmations"].append(passend[0]["id"])
