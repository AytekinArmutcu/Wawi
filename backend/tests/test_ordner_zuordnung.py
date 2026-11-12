"""
Ordner sind privat - auch beim Zuordnen (AUDIT.md #30).

Ordner gehoeren ihrem Ersteller, sofern nicht ``is_public``. Listen,
Umbenennen und Loeschen hielten sich daran; die **Zuordnung** eines Belegs tat
es nicht: ``folder_id`` lief als gewoehnliches Feld durch den PUT und wurde
ungeprueft geschrieben.

Wer eine fremde Ordner-ID kennt oder raet, legt seinen Beleg damit in einen
Ordner, den er selbst nicht sieht - der Beleg verschwindet fuer ihn aus der
Uebersicht und taucht beim Besitzer unerwartet auf.

Dazu der zweite Teil: **Admins konnten fremde Ordner nicht verwalten.**
Verlaesst ein Mitarbeiter die Firma, blieben seine privaten Ordner samt
Inhalt liegen und niemand kam mehr heran.

Integrationstest: es braucht zwei Nutzer.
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
PASSWORT = "TestPasswort2026!"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def aufraeumen(session):
    ids = {"users": [], "quote-folders": [], "sales-quotes": [], "customers": []}
    yield ids
    for pfad in ("sales-quotes", "quote-folders", "customers", "users"):
        for oid in ids[pfad]:
            nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{oid}", timeout=TIMEOUT), f"/api/{pfad}/{oid}")


@pytest.fixture
def kollege(session, aufraeumen):
    """Ein zweiter Mitarbeiter mit eigener Sitzung."""
    r = session.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": f"ordner_{uuid.uuid4().hex[:8]}@test.de",
        "password": PASSWORT, "first_name": "Kollege", "last_name": "Test",
        "role": "employee",
        # Der Kollege legt im Test auch Kunden an - Rechte entsprechend.
        "permissions": {"can_view_sales": True, "can_create_sales": True,
                        "can_edit_sales": True, "can_delete_sales": True,
                        "can_view_master_data": True, "can_create_master_data": True},
    })
    assert r.status_code in (200, 201), r.text
    nutzer = r.json()
    aufraeumen["users"].append(nutzer["id"])

    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    an = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                json={"email": nutzer["email"], "password": PASSWORT})
    assert an.status_code == 200, an.text
    s.headers.update({"Authorization": f"Bearer {an.json()['access_token']}"})
    return s


def _ordner(sess, aufraeumen, oeffentlich=False) -> dict:
    r = sess.post(f"{BASE_URL}/api/quote-folders", timeout=TIMEOUT,
                  json={"name": f"Ordner_{uuid.uuid4().hex[:6]}", "is_public": oeffentlich})
    assert r.status_code in (200, 201), r.text
    ordner = r.json()
    aufraeumen["quote-folders"].append(ordner["id"])
    return ordner


def _angebot(sess, aufraeumen) -> dict:
    kunde = sess.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-ORD-{uuid.uuid4().hex[:6]}",
        "company": f"ORDNER GmbH {uuid.uuid4().hex[:4]}",
        "first_name": "Ordner", "last_name": "Test",
    })
    assert kunde.status_code == 200, kunde.text
    aufraeumen["customers"].append(kunde.json()["id"])

    r = sess.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde.json()["id"],
        "customer_name": kunde.json()["company"],
        "items": [{"position_number": 1, "article_id": f"art-{uuid.uuid4().hex[:6]}",
                   "article_name": "ORDNER_Artikel", "quantity": 1000,
                   "price_per_1000": 100.0, "width": 100, "length": 200,
                   "staffed_prices": [{"quantity": 1000}]}],
    })
    assert r.status_code in (200, 201), r.text
    quote = r.json()
    quote["id"] = quote.get("id") or quote["quote_id"]
    aufraeumen["sales-quotes"].append(quote["id"])
    return quote


# ---------------------------------------------------------------------------
# Zuordnung
# ---------------------------------------------------------------------------

def test_eigener_ordner_geht_weiter(session, aufraeumen):
    """Bestandsverhalten."""
    ordner = _ordner(session, aufraeumen)
    quote = _angebot(session, aufraeumen)
    r = session.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                    json={"folder_id": ordner["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["folder_id"] == ordner["id"]


def test_oeffentlicher_ordner_geht_weiter(session, kollege, aufraeumen):
    ordner = _ordner(session, aufraeumen, oeffentlich=True)
    quote = _angebot(kollege, aufraeumen)
    r = kollege.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                    json={"folder_id": ordner["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_fremder_privatordner_wird_abgelehnt(session, kollege, aufraeumen):
    """Der Kern des Befunds."""
    fremd = _ordner(session, aufraeumen)          # gehoert dem Admin, privat
    quote = _angebot(kollege, aufraeumen)

    r = kollege.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                    json={"folder_id": fremd["id"]}, timeout=TIMEOUT)
    assert r.status_code == 404, r.text

    aktuell = kollege.get(f"{BASE_URL}/api/sales-quotes/{quote['id']}", timeout=TIMEOUT).json()
    assert not aktuell.get("folder_id"), "Beleg liegt trotzdem im fremden Ordner"


def test_erfundener_ordner_wird_abgelehnt(session, aufraeumen):
    quote = _angebot(session, aufraeumen)
    r = session.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                    json={"folder_id": "gibt-es-nicht"}, timeout=TIMEOUT)
    assert r.status_code == 404, r.text


def test_aus_dem_ordner_nehmen_bleibt_erlaubt(session, aufraeumen):
    ordner = _ordner(session, aufraeumen)
    quote = _angebot(session, aufraeumen)
    assert session.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                       json={"folder_id": ordner["id"]}, timeout=TIMEOUT).status_code == 200
    r = session.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                    json={"folder_id": None}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# Verwalten
# ---------------------------------------------------------------------------

def test_fremder_ordner_bleibt_fuer_mitarbeiter_gesperrt(session, kollege, aufraeumen):
    fremd = _ordner(session, aufraeumen)
    r = kollege.put(f"{BASE_URL}/api/quote-folders/{fremd['id']}",
                    json={"name": "gekapert"}, timeout=TIMEOUT)
    assert r.status_code == 403, r.text


def test_admin_darf_fremde_ordner_verwalten(session, kollege, aufraeumen):
    """Sonst bleiben die Ordner eines ausgeschiedenen Mitarbeiters fuer immer
    liegen - samt der Belege darin."""
    fremd = _ordner(kollege, aufraeumen)          # gehoert dem Mitarbeiter
    r = session.put(f"{BASE_URL}/api/quote-folders/{fremd['id']}",
                    json={"name": "Uebernommen"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Uebernommen"
