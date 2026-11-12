"""Auftragsbestaetigung loeschen - nur Admin, nur ohne Folgebelege (seit 2026-11-12).

Bis dahin loeschte ``DELETE /order-confirmations/{id}`` ohne jede Pruefung,
mit dem Recht "Verkauf loeschen". Verpackungspositionen, Lieferscheine und
Rechnungen zeigten danach ins Leere, die Entnahmen aus dem Lager waren weg
(dieselbe Ware liess sich nach einer neuen AB erneut entnehmen), und eine
bestellte Bestellung hatte keine AB mehr (CLAUDE.md 5.5e).

Integrationstests gegen die laufende API mit eigenen Daten (`_testdaten`),
dazu der Loeschfilter gegen die Datenbank. Nie ``send-email``.
"""
import inspect
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, Testdaten, artikelnummer, direkt_entfernen, sitzung  # noqa: E402

TIMEOUT = 30
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


@pytest.fixture
def daten():
    d = Testdaten(sitzung(), f"TEST_ABLoeschen_{uuid.uuid4().hex[:6]}")
    yield d
    d.aufraeumen()


def _loeschen(daten, ab_id, session=None):
    return (session or daten.s).delete(f"{BASE_URL}/api/order-confirmations/{ab_id}",
                                       timeout=TIMEOUT)


def _gibt_es(daten, ab_id) -> bool:
    return daten.s.get(f"{BASE_URL}/api/order-confirmations/{ab_id}",
                       timeout=TIMEOUT).status_code == 200


# ---------------------------------------------------------------------------
# Ohne Folgebelege
# ---------------------------------------------------------------------------

@braucht_api
def test_ab_ohne_folgebelege_wird_geloescht_und_laesst_sich_neu_anlegen(daten):
    angebot = daten.angebot()
    ab = daten.auftragsbestaetigung(angebot["id"])

    r = _loeschen(daten, ab["id"])
    assert r.status_code == 200, r.text
    assert not _gibt_es(daten, ab["id"])

    # Der Doppelschutz von convert-to-confirmation laesst wieder eine AB zu.
    neu = daten.auftragsbestaetigung(angebot["id"])
    assert neu["id"] != ab["id"]
    assert neu["sales_quote_id"] == angebot["id"]
    # Am Angebot aendert die Umwandlung nichts - es bleibt Entwurf.
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["status"] == "draft"


@braucht_api
def test_mitarbeiter_mit_verkauf_loeschen_bekommt_403(daten):
    ab = daten.auftragsbestaetigung(daten.angebot()["id"])
    email = f"ab-loeschen-{uuid.uuid4().hex[:8]}@example.com"
    passwort = "AbLoeschen-" + uuid.uuid4().hex[:10]
    r = daten.s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "role": "employee",
        "first_name": "A", "last_name": "L",
        "permissions": {"can_view_sales": True, "can_edit_sales": True,
                        "can_delete_sales": True},
    })
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/users/{r.json()['id']}")
    m = requests.Session()
    login = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
                   timeout=TIMEOUT)
    assert login.status_code == 200, login.text
    m.headers["Authorization"] = f"Bearer {login.json()['access_token']}"

    r = _loeschen(daten, ab["id"], session=m)
    assert r.status_code == 403, r.text
    assert _gibt_es(daten, ab["id"])


@braucht_api
def test_unbekannte_ab_ist_404(daten):
    assert _loeschen(daten, f"gibt-es-nicht-{uuid.uuid4().hex}").status_code == 404


# ---------------------------------------------------------------------------
# Was an ihr haengt
# ---------------------------------------------------------------------------

@braucht_api
def test_ab_zu_bestellter_bestellung_bleibt(daten):
    vorgang = daten.bestellt()
    ab, bestellung = vorgang["ab"], vorgang["bestellung"]

    r = _loeschen(daten, ab["id"])
    assert r.status_code == 409, r.text
    assert bestellung["order_number"] in r.json()["detail"]
    assert _gibt_es(daten, ab["id"])


@braucht_api
def test_bestellung_zurueck_auf_entwurf_gibt_die_ab_frei(daten):
    vorgang = daten.bestellt()
    ab, bestellung = vorgang["ab"], vorgang["bestellung"]
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}",
                    json={"status": "draft"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    r = _loeschen(daten, ab["id"])
    assert r.status_code == 200, r.text
    assert not _gibt_es(daten, ab["id"])


@braucht_api
def test_nach_wareneingang_und_lieferschein_bleibt_die_ab(daten):
    kette = daten.lieferkette()
    ab = kette["ab"]

    r = _loeschen(daten, ab["id"])
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert "Verpackungsposition" in detail
    assert "Lieferschein" in detail
    assert _gibt_es(daten, ab["id"])


@braucht_api
def test_lieferschein_allein_sperrt(daten):
    ab = daten.auftragsbestaetigung(daten.angebot()["id"])
    r = daten.s.post(f"{BASE_URL}/api/delivery-notes", timeout=TIMEOUT, json={
        "order_confirmation_id": ab["id"], "confirmation_number": ab["confirmation_number"],
        "customer_id": ab["customer_id"], "items": [{"article_name": "X", "quantity": 1}]})
    assert r.status_code == 200, r.text
    lieferschein = r.json()
    daten.merken(f"/api/delivery-notes/{lieferschein['id']}")

    r = _loeschen(daten, ab["id"])
    assert r.status_code == 409, r.text
    assert f"Lieferschein {lieferschein['delivery_note_number']}" in r.json()["detail"]


@braucht_api
def test_rechnung_sperrt(daten):
    ab = daten.auftragsbestaetigung(daten.angebot()["id"])
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": ab["customer_id"],
        "order_confirmation_id": ab["id"],
        "items": [{"article_name": "X", "quantity": 1000, "price_per_1000": 10.0}]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")

    r = _loeschen(daten, ab["id"])
    assert r.status_code == 409, r.text
    assert f"Rechnung {rechnung['invoice_number']}" in r.json()["detail"]


@braucht_api
def test_nach_dem_auslagern_bleibt_die_ab(daten):
    produkt = daten.artikel(variants=[{
        "article_number_7": artikelnummer("7"), "material": "PE",
        "material_thickness": 60.0, "width": 120.0, "length": 240.0}])
    variante = produkt["variants"][0]
    r = daten.s.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
        "article_id": produkt["id"], "variant_id": variante["id"],
        "price_per_1000": 88.0, "min_stock": 0, "initial_quantity": 10000})
    assert r.status_code == 200, r.text
    daten.merken(f"/api/stock-articles/{r.json()['id']}")
    position = {
        "position_number": 1, "article_id": produkt["id"], "article_name": produkt["name"],
        "variant_id": variante["id"], "variant_number": variante["article_number_7"],
        "quantity": 4000, "price_per_1000": 88.0, "staffed_prices": [{"quantity": 4000}],
        "is_stock_item": True, "stock_article_id": r.json()["id"],
    }
    try:
        angebot = daten.angebot(positionen=[position])
        daten.freigeben(angebot["id"])
        ab = daten.auftragsbestaetigung(angebot["id"])
        vorschau = daten.lesen(f"/api/order-confirmations/{ab['id']}/stock-items")["items"][0]
        r = daten.s.post(f"{BASE_URL}/api/order-confirmations/{ab['id']}/pick-stock",
                         timeout=TIMEOUT,
                         json={"picks": [{"item_id": vorschau["item_id"], "quantity": 4000}]})
        assert r.status_code == 200 and r.json()["success"], r.text

        r = _loeschen(daten, ab["id"])
        assert r.status_code == 409, r.text
        detail = r.json()["detail"]
        assert "Lagerware ausgelagert" in detail
        assert _gibt_es(daten, ab["id"])
    finally:
        # Die Lagerpositionen der eigenen Testprodukte (Bestand und Entnahme).
        direkt_entfernen("packing_items", filter_={"article_id": produkt["id"]})


# ---------------------------------------------------------------------------
# Bedingt loeschen
# ---------------------------------------------------------------------------

def test_der_loeschfilter_haelt_entnahmen_und_bestellbezug_fest():
    from routes import sales

    filter_ = sales._ab_loeschfilter({"id": "ab1", "purchase_order_id": None})
    assert filter_["id"] == "ab1"
    assert "purchase_order_id" in filter_ and filter_["purchase_order_id"] is None
    assert filter_["items"] == {"$not": {"$elemMatch": sales._AB_POSITION_MIT_ENTNAHME}}
    quelle = inspect.getsource(sales.delete_order_confirmation)
    assert "delete_one(_ab_loeschfilter(ab))" in quelle
    assert "ab_anlage_sperre" in quelle
    assert "UserRole.ADMIN" in quelle


@pytest.mark.skipif(not os.environ.get("MONGO_URL", "").startswith("mongodb://")
                    or not BASE_URL, reason="keine Datenbank")
def test_der_loeschfilter_trifft_keine_ab_mit_entnahme_oder_neuer_bestellung():
    """Zwischen Pruefung und Loeschen gebuchte Entnahme oder uebernommene AB:
    der Filter trifft sie nicht mehr. Gegen eine Wegwerf-Sammlung."""
    from pymongo import MongoClient

    from routes import sales

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    db = client[f"test_ab_loeschfilter_{uuid.uuid4().hex[:8]}"]
    try:
        gelesen = {"id": "ab1", "purchase_order_id": None, "items": [{"id": "p1"}]}
        filter_ = sales._ab_loeschfilter(gelesen)
        faelle = {
            "unveraendert": ({"id": "ab1", "items": [{"id": "p1"}]}, 1),
            "ohne Positionen": ({"id": "ab1"}, 1),
            "Entnahme gebucht": ({"id": "ab1", "items": [{"id": "p1", "picked_quantity": 500}]}, 0),
            "Entnahme-Protokoll": ({"id": "ab1", "items": [
                {"id": "p1", "stock_picks": [{"quantity": 1}]}]}, 0),
            "leeres Protokoll": ({"id": "ab1", "items": [{"id": "p1", "stock_picks": []}]}, 1),
            "von Bestellung uebernommen": ({"id": "ab1", "purchase_order_id": "o1",
                                            "items": [{"id": "p1"}]}, 0),
        }
        for name, (dok, erwartet) in faelle.items():
            db.ab.delete_many({})
            db.ab.insert_one(dict(dok))
            assert db.ab.count_documents(filter_) == erwartet, name
    finally:
        client.drop_database(db.name)
        client.close()
