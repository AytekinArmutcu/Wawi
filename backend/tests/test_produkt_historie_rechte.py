"""
Produkthistorie: jede Belegart nur mit ihrem Leserecht.

`GET /articles/{id}/history` hängt am Modul-Wächter `master_data`. Ohne eigene
Prüfung sähe jeder, der Produkte sehen darf, Einkaufspreise (Bestellung) und
Umsatz (Rechnung). Angebot und AB brauchen `can_view_sales`, die Bestellung
`can_view_purchase`, die Rechnung `can_view_accounting`; ohne Recht wird die
Belegart gar nicht geladen, und ihre Kennzahlen stehen auf `None`.

Ein Sucher hält die Prüfung vor dem Laden fest; über die API legt der Test
zwei Mitarbeiter an und pseudonymisiert sie danach.
"""
import inspect
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

from _testdaten import nach_409_direkt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
PASSWORT = "Historie-Test-" + uuid.uuid4().hex[:10]


def test_jede_belegart_hat_ihr_recht():
    from models.user import UserPermissions
    from services.article_history import BELEGARTEN

    assert {t: a["recht"] for t, a in BELEGARTEN.items()} == {
        "quote": "can_view_sales", "confirmation": "can_view_sales",
        "purchase_order": "can_view_purchase", "invoice": "can_view_accounting",
    }
    assert all(a["recht"] in UserPermissions.model_fields for a in BELEGARTEN.values())


def test_geladen_wird_nur_hinter_der_pruefung():
    from routes import articles

    quelle = inspect.getsource(articles.get_article_history)
    assert "if not sichtbar[typ]:" in quelle
    assert quelle.index("if not sichtbar[typ]:") < quelle.index("alle_dokumente(")


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    angelegt = {"nutzer": [], "pfade": []}
    yield s, angelegt
    for pfad in reversed(angelegt["pfade"]):
        nach_409_direkt(s.delete(f"{BASE_URL}{pfad}", timeout=30), f"{pfad}")
    for nutzer_id in angelegt["nutzer"]:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


def _anlegen(admin, pfad, daten, huelle=None):
    s, angelegt = admin
    r = s.post(f"{BASE_URL}{pfad}", json=daten, timeout=30)
    assert r.status_code in (200, 201), r.text
    obj = r.json()[huelle] if huelle else r.json()
    angelegt["pfade"].append(f"{pfad}/{obj['id']}")
    return obj


@pytest.fixture(scope="module")
def produkt(admin):
    """Ein Produkt mit Angebot und Rechnung."""
    zusatz = uuid.uuid4().hex[:6]
    kunde = _anlegen(admin, "/api/customers", {
        "company": f"TEST_HistRechte {zusatz}", "first_name": "T", "last_name": zusatz,
        "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                            "postal_code": "10115", "city": "Berlin", "country": "DE"}})
    art = _anlegen(admin, "/api/articles", {"name": f"TEST_HistRechte {zusatz}"}, huelle="article")
    position = {"position_number": 1, "article_id": art["id"], "article_name": art["name"],
                "material": "pe", "material_thickness": 50, "width": 100, "length": 200,
                "quantity": 5000, "price_per_1000": 120.0}
    _anlegen(admin, "/api/sales-quotes", {"customer_id": kunde["id"], "items": [position]})
    _anlegen(admin, "/api/invoices", {
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "items": [{"article_id": art["id"], "article_name": art["name"], "quantity": 5000,
                   "price_per_1000": 120, "total_price": 600, "tax_rate": 19.0}]})
    return art


def _mitarbeiter(admin, rechte: dict) -> requests.Session:
    s, angelegt = admin
    email = f"hist-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Hist", "last_name": "Test", "permissions": rechte,
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt["nutzer"].append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m


def _historie(s, produkt):
    r = s.get(f"{BASE_URL}/api/articles/{produkt['id']}/history", timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


@braucht_api
def test_nur_verkauf_sieht_keine_rechnung_und_keinen_umsatz(admin, produkt):
    m = _mitarbeiter(admin, {"can_view_master_data": True, "can_view_sales": True})
    h = _historie(m, produkt)
    assert {z["typ"] for z in h["eintraege"]} == {"quote"}
    assert h["sichtbar"] == {"quote": True, "confirmation": True,
                             "purchase_order": False, "invoice": False}
    assert h["kennzahlen"]["umsatz_netto"] is None and h["kennzahlen"]["ek_je_1000"] is None


@braucht_api
def test_mit_buchhaltung_kommen_rechnung_und_umsatz(admin, produkt):
    m = _mitarbeiter(admin, {"can_view_master_data": True, "can_view_accounting": True})
    h = _historie(m, produkt)
    assert {z["typ"] for z in h["eintraege"]} == {"invoice"}
    assert h["kennzahlen"]["menge_verkauft"] == 0            # Rechnung ist Entwurf
    assert h["kennzahlen"]["umsatz_netto"] == 0
