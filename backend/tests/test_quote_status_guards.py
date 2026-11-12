"""
Statuswaechter im Verkauf (AUDIT.md #12).

Drei Luecken im Ablauf Angebot -> Bestellung:

* **Freigabe ohne Guard.** `approve` prueft den Status nicht. Ein bereits
  bestelltes Angebot (`ordered`) fiel damit auf `approved` zurueck - und
  `convert-to-purchase-order` war wieder erreichbar.
* **Bestellen ohne Guard.** Die Umwandlung akzeptiert `ordered` ausdruecklich
  (gedacht als Wiederholung nach einem Abbruch), prueft aber nicht, ob es
  schon Bestellungen gibt. Ein zweiter Klick erzeugte einen kompletten
  zweiten Bestellsatz mit neuer BEST-Nummer ueber dieselben Positionen; im
  Wareneingang entstanden dazu doppelte Packing-Items.
* **Loeschen ohne Guard.** Ein Angebot mit Bestellung oder AB liess sich
  loeschen. Die Folgebelege ziehen ihren Inhalt aber aus dem Angebot
  (`resolve_confirmation_items`, Druckdaten-Kette) und liefen danach ins Leere.

Integrationstest gegen die laufende API - die Sperren haengen an echten
Folgebelegen und lassen sich ohne die nicht pruefen.
"""
import os
import uuid

import pytest
import requests

from _testdaten import nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def aufraeumen(session):
    ids = {"sales-quotes": [], "customers": [], "suppliers": [], "purchase-orders": [],
           "articles": []}
    yield ids
    for pfad in ("purchase-orders", "sales-quotes", "articles", "customers", "suppliers"):
        for oid in ids[pfad]:
            nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{oid}", timeout=TIMEOUT), f"/api/{pfad}/{oid}")


@pytest.fixture(scope="module")
def stammdaten(session, aufraeumen):
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"STATUSGUARD_{uuid.uuid4().hex[:6]}",
        "first_name": "Test", "last_name": "Kunde",
    })
    assert kunde.status_code in (200, 201), kunde.text
    kunde = kunde.json()
    aufraeumen["customers"].append(kunde["id"])

    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "name": f"STATUSGUARD_L_{uuid.uuid4().hex[:6]}",
    })
    assert lieferant.status_code in (200, 201), lieferant.text
    lieferant = lieferant.json()
    aufraeumen["suppliers"].append(lieferant["id"])

    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"STATUSGUARD_A_{uuid.uuid4().hex[:6]}",
    })
    assert artikel.status_code in (200, 201), artikel.text
    # Die Artikelanlage antwortet mit {"article": {...}}, nicht flach.
    artikel = artikel.json()["article"]
    aufraeumen["articles"].append(artikel["id"])
    return {"kunde": kunde, "lieferant": lieferant, "artikel": artikel}


def _angebot(session, stammdaten, aufraeumen):
    """Ein freigabefaehiges Angebot mit einer Position anlegen."""
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": stammdaten["kunde"]["id"],
        "customer_name": stammdaten["kunde"]["company"],
        "items": [{
            "position_number": 1,
            "article_id": stammdaten["artikel"]["id"],
            "article_name": stammdaten["artikel"]["name"],
            "quantity": 1000,
            "price_per_1000": 100.0,
            "purchase_price_per_1000": 60.0,
            "width": 100, "length": 200,
            "staffed_prices": [{"quantity": 1000}],
            "supplier_id": stammdaten["lieferant"]["id"],
            "supplier_name": stammdaten["lieferant"]["name"],
        }],
    })
    assert r.status_code in (200, 201), r.text
    quote = r.json()
    quote_id = quote.get("id") or quote["quote_id"]
    quote["id"] = quote_id
    aufraeumen["sales-quotes"].append(quote_id)
    return quote


def _freigeben(session, quote_id):
    return session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve", timeout=TIMEOUT)


def _bestellen(session, quote_id):
    return session.post(
        f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Freigabe
# ---------------------------------------------------------------------------

def test_freigabe_ist_wiederholbar_solange_nicht_bestellt(session, stammdaten, aufraeumen):
    """Die Freigabe-Maske darf eine geaenderte Auswahl nachtragen."""
    quote = _angebot(session, stammdaten, aufraeumen)
    assert _freigeben(session, quote["id"]).status_code == 200
    assert _freigeben(session, quote["id"]).status_code == 200


def test_nach_dem_bestellen_keine_erneute_freigabe(session, stammdaten, aufraeumen):
    """Der Kern: sonst faellt der Status auf `approved` zurueck und die
    Umwandlung ist wieder erreichbar."""
    quote = _angebot(session, stammdaten, aufraeumen)
    assert _freigeben(session, quote["id"]).status_code == 200

    r = _bestellen(session, quote["id"])
    assert r.status_code == 200, r.text
    for o in r.json().get("orders", []) or []:
        if o.get("id"):
            aufraeumen["purchase-orders"].append(o["id"])

    r = _freigeben(session, quote["id"])
    assert r.status_code == 409, r.text
    assert "erneut" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Bestellen
# ---------------------------------------------------------------------------

def test_zweite_bestellung_wird_abgelehnt(session, stammdaten, aufraeumen):
    """Ein zweiter Klick erzeugte vorher einen kompletten zweiten Bestellsatz."""
    quote = _angebot(session, stammdaten, aufraeumen)
    assert _freigeben(session, quote["id"]).status_code == 200

    r = _bestellen(session, quote["id"])
    assert r.status_code == 200, r.text
    for o in r.json().get("orders", []) or []:
        if o.get("id"):
            aufraeumen["purchase-orders"].append(o["id"])

    r = _bestellen(session, quote["id"])
    assert r.status_code == 409, r.text
    assert "bereits Bestellungen" in r.json()["detail"]


def test_ohne_freigabe_keine_bestellung(session, stammdaten, aufraeumen):
    """Bestandsverhalten, unveraendert."""
    quote = _angebot(session, stammdaten, aufraeumen)
    r = _bestellen(session, quote["id"])
    assert r.status_code == 400, r.text


# ---------------------------------------------------------------------------
# Loeschen
# ---------------------------------------------------------------------------

def test_angebot_ohne_folgebelege_ist_loeschbar(session, stammdaten, aufraeumen):
    quote = _angebot(session, stammdaten, aufraeumen)
    r = session.delete(f"{BASE_URL}/api/sales-quotes/{quote['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aufraeumen["sales-quotes"].remove(quote["id"])


def test_freigegebenes_angebot_ohne_folgebelege_bleibt_loeschbar(session, stammdaten, aufraeumen):
    """Bewusst erlaubt: an einem freigegebenen Angebot ohne Folgebeleg haengt
    nichts, das ins Leere laufen koennte."""
    quote = _angebot(session, stammdaten, aufraeumen)
    assert _freigeben(session, quote["id"]).status_code == 200
    r = session.delete(f"{BASE_URL}/api/sales-quotes/{quote['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aufraeumen["sales-quotes"].remove(quote["id"])


def test_angebot_mit_bestellung_ist_nicht_loeschbar(session, stammdaten, aufraeumen):
    """Der Kern: die Folgebelege ziehen ihren Inhalt aus dem Angebot."""
    quote = _angebot(session, stammdaten, aufraeumen)
    assert _freigeben(session, quote["id"]).status_code == 200
    r = _bestellen(session, quote["id"])
    assert r.status_code == 200, r.text
    for o in r.json().get("orders", []) or []:
        if o.get("id"):
            aufraeumen["purchase-orders"].append(o["id"])

    r = session.delete(f"{BASE_URL}/api/sales-quotes/{quote['id']}", timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "Folgebelege" in r.json()["detail"] or "Status" in r.json()["detail"]


def test_unbekanntes_angebot_bleibt_404(session):
    r = session.delete(f"{BASE_URL}/api/sales-quotes/gibt-es-nicht", timeout=TIMEOUT)
    assert r.status_code == 404
