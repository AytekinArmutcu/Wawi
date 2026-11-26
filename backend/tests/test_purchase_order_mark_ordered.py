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
    """Produkt, Kunde und Lieferant - selbst angelegt (`_testdaten`, CLAUDE.md
    §8), plus Aufraeumer.

    Bis 2026-11-26 nahm die Datei den ersten vorhandenen Lieferanten und
    sprang ohne ihn aus - in der CI (leere Datenbank) also immer. Dass dort
    ein Test seit Langem rot war, fiel deshalb nicht auf.
    """
    from _testdaten import Testdaten, sitzung
    tag = uuid.uuid4().hex[:8]
    daten = Testdaten(sitzung(), f"TEST_Bestellt_{tag}")
    bag = {"confirmations": [], "orders": [], "quotes": []}

    def _cleanup():
        for cid in bag["confirmations"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/order-confirmations/{cid}", headers=headers, timeout=TIMEOUT), "order_confirmations", cid)
        for oid in bag["orders"]:
            requests.delete(f"{BASE_URL}/api/purchase-orders/{oid}", headers=headers, timeout=TIMEOUT)
        bestellungen_direkt_entfernen(bag["orders"])
        for qid in bag["quotes"]:
            requests.delete(f"{BASE_URL}/api/sales-quotes/{qid}", headers=headers, timeout=TIMEOUT)
        daten.aufraeumen()

    request.addfinalizer(_cleanup)
    return {"article": daten.artikel(), "customer": daten.kunde(), "supplier": daten.lieferant(),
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
    """Gegenprobe: "Bestellt" gelingt, sobald das Angebot freigegeben ist.

    Seit 2026-10-12 (CLAUDE.md 5.14) laesst sich ein Angebot **nicht erneut
    freigeben, solange es eine Bestellung gibt** (`hat_bestellung`, 409). Bis
    2026-11-26 setzte dieser Test das Angebot per `PUT` zurueck und gab es
    danach mit bestehender Bestellung wieder frei - ohne die Antwort der
    Freigabe zu pruefen; er war seitdem rot (in der CI unsichtbar, die Datei
    sprang ohne Lieferanten aus). Der Weg, den die Regel laesst: den
    Bestellentwurf loeschen, freigeben, neu bestellen.
    """
    res = _quick_create(scenario, headers, with_quote=True)
    quote_id = res["sales_quote_id"]

    r = requests.put(f"{BASE_URL}/api/sales-quotes/{quote_id}",
                     json={"status": "draft", "approved": False}, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _set_ordered(res["order_id"], headers).status_code == 400

    # Mit Bestellung keine erneute Freigabe (5.14).
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 409 and "Bestellung" in r.text, r.text

    # Den Entwurf loeschen, freigeben, neu bestellen.
    r = requests.delete(f"{BASE_URL}/api/purchase-orders/{res['order_id']}",
                        headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    order_id = r.json().get("order_id") or r.json()["orders"][0]["order_id"]
    scenario["bag"]["orders"].append(order_id)

    r = _set_ordered(order_id, headers)
    assert r.status_code == 200, r.text
    assert _order(order_id, headers)["status"] == "ordered"

    confirmations = requests.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 2000},
                                 headers=headers, timeout=TIMEOUT).json()
    passend = [c for c in confirmations if c.get("purchase_order_id") == order_id]
    assert passend, "Auftragsbestätigung fehlt nach der Freigabe"
    scenario["bag"]["confirmations"].append(passend[0]["id"])
