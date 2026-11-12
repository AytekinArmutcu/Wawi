"""
Dieselbe Lagerware geht nur einmal aus dem Lager (AUDIT.md #62).

`PUT /order-confirmations/{id}` liess `picked_quantity` und `stock_picks`
ueberschreiben. `pick-stock` rechnet daraus die noch offene Menge - wer sie
auf 0 setzte, bekam dieselbe Ware ein zweites Mal. Das geschah auch ohne
Absicht: die Detailseite speichert das ganze Objekt mit dem Stand von vor
einer inzwischen gelaufenen Auslagerung.

Integrationstest gegen die laufende API, mit echtem Lagerbestand.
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
MENGE = 4000


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def ab(session, request):
    """Lagerware mit 10.000 Stk., eine AB ueber 4.000 davon."""
    tag = uuid.uuid4().hex[:8]
    bag = {"articles": [], "stock_articles": [], "customers": [], "quotes": [],
           "confirmations": []}

    def aufraeumen():
        alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                           timeout=TIMEOUT).json()
        for p in alle:
            if p.get("article_id") in bag["articles"]:
                session.delete(f"{BASE_URL}/api/packing-items/{p['id']}", timeout=TIMEOUT)
        for art, pfad in (("confirmations", "order-confirmations"), ("quotes", "sales-quotes"),
                          ("stock_articles", "stock-articles"), ("customers", "customers"),
                          ("articles", "articles")):
            for x in bag[art]:
                nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{x}", timeout=TIMEOUT), f"/api/{pfad}/{x}")

    request.addfinalizer(aufraeumen)

    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"ZZ-Test AB-Entnahme {tag}", "article_type": "stock_item",
        "variants": [{"id": str(uuid.uuid4()), "article_number_7": artikelnummer("6"),
                      "material": "PE", "material_thickness": 60.0,
                      "width": 120.0, "length": 240.0}]})
    assert artikel.status_code == 200, artikel.text
    artikel = artikel.json()["article"]
    bag["articles"].append(artikel["id"])
    variante = artikel["variants"][0]

    lager = session.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
        "article_id": artikel["id"], "variant_id": variante["id"],
        "price_per_1000": 88.0, "purchase_price_per_1000": 55.0,
        "min_stock": 0, "initial_quantity": BESTAND})
    assert lager.status_code == 200, lager.text
    bag["stock_articles"].append(lager.json()["id"])

    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"ZZ-Test AB-Kunde {tag}", "customer_number": f"TMP-AE-{tag}",
        "customer_type": "kunde", "first_name": "AB", "last_name": f"Kunde {tag}"})
    assert kunde.status_code == 200, kunde.text
    bag["customers"].append(kunde.json()["id"])

    angebot = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde.json()["id"],
        "items": [{
            "position_number": 1, "article_id": artikel["id"], "article_name": artikel["name"],
            "variant_id": variante["id"], "variant_number": variante["article_number_7"],
            "quantity": MENGE, "price_per_1000": 88.0, "purchase_price_per_1000": 55.0,
            "staffed_prices": [{"quantity": MENGE}],
            "is_stock_item": True, "stock_article_id": lager.json()["id"],
        }]})
    assert angebot.status_code == 200, angebot.text
    quote_id = angebot.json()["quote_id"]
    bag["quotes"].append(quote_id)
    assert session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                        timeout=TIMEOUT).status_code == 200
    r = session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-confirmation",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ab_id = r.json()["confirmation_id"]
    bag["confirmations"].append(ab_id)
    return {"id": ab_id, "article_id": artikel["id"]}


def _lesen(session, ab_id) -> dict:
    r = session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _auslagern(session, ab_id):
    """Die Positions-ID kommt aus der AB selbst: ist alles ausgelagert, fuehrt
    die Liste der offenen Lagerpositionen sie womoeglich gar nicht mehr."""
    item_id = _lesen(session, ab_id)["items"][0]["id"]
    return session.post(f"{BASE_URL}/api/order-confirmations/{ab_id}/pick-stock", timeout=TIMEOUT,
                        json={"picks": [{"item_id": item_id, "quantity": MENGE}]})


def _bestand(session, article_id) -> int:
    body = session.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT).json()
    zeile = next((i for i in body["items"] if i["article_id"] == article_id), None)
    return int((zeile or {}).get("offen") or 0)


def test_zuruecksetzen_der_entnahme_wirkt_nicht(session, ab):
    """Der Kern des Befunds: `picked_quantity` auf 0 - danach darf ein zweites
    Auslagern nichts mehr aus dem Lager nehmen."""
    r = _auslagern(session, ab["id"])
    assert r.status_code == 200 and r.json()["success"], r.text
    assert _bestand(session, ab["article_id"]) == BESTAND - MENGE

    beleg = _lesen(session, ab["id"])
    items = [{**i, "picked_quantity": 0, "stock_picks": []} for i in beleg["items"]]
    r = session.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}",
                    json={"items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _lesen(session, ab["id"])["items"][0]["picked_quantity"] == MENGE

    _auslagern(session, ab["id"])
    assert _bestand(session, ab["article_id"]) == BESTAND - MENGE


def test_speichern_mit_altem_stand_loescht_die_entnahme_nicht(session, ab):
    """Der Weg ohne Absicht: die Detailseite hat die AB vor dem Auslagern
    geladen und speichert danach das ganze Objekt."""
    alt = _lesen(session, ab["id"])
    r = _auslagern(session, ab["id"])
    assert r.status_code == 200 and r.json()["success"], r.text

    r = session.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}",
                    json={**alt, "notes": "nach dem Auslagern gespeichert"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    nachher = _lesen(session, ab["id"])
    assert nachher["items"][0]["picked_quantity"] == MENGE
    assert nachher["notes"] == "nach dem Auslagern gespeichert"


def test_ausgelagerte_position_laesst_sich_nicht_entfernen(session, ab):
    """Geloescht und neu angelegt gaelte sie als nicht entnommen."""
    r = _auslagern(session, ab["id"])
    assert r.status_code == 200 and r.json()["success"], r.text

    r = session.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}",
                    json={"items": []}, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "4.000 Stk." in r.json()["detail"]
    assert len(_lesen(session, ab["id"])["items"]) == 1
