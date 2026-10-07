"""
Kundenumsatz ist eine Buchhaltungszahl: `can_view_accounting`.

`GET /customers/{id}/sales` und `/products` liegen im Kunden-Router, der am
Modul `master_data` hängt. Bis 2026-10-07 sah damit jeder, der Kunden pflegen
darf, Umsatz, offene Posten und gekaufte Artikel samt Preisen — dieselbe Lücke,
die das Dashboard mit AUDIT.md #131 geschlossen hat.

Ein Sucher hält die Prüfung an beiden Endpunkten fest; über die API legt der
Test zwei Mitarbeiter an (nur Stammdaten / Stammdaten + Buchhaltung) und
pseudonymisiert sie danach.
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

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
PASSWORT = "Umsatz-Test-" + uuid.uuid4().hex[:10]
ENDPUNKTE = ("sales", "products")


@pytest.mark.parametrize("name", ["get_customer_sales", "get_customer_products"])
def test_beide_endpunkte_pruefen_das_recht(name):
    from routes import customers

    quelle = inspect.getsource(getattr(customers, name))
    assert "_assert_umsatz_recht(current_user)" in quelle
    assert quelle.index("_assert_umsatz_recht") < quelle.index("_umsatz_belege(")
    assert customers.UMSATZ_RECHT == "can_view_accounting"


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    angelegt = {"nutzer": [], "kunden": [], "rechnungen": []}
    yield s, angelegt
    for rechnung_id in angelegt["rechnungen"]:
        s.delete(f"{BASE_URL}/api/invoices/{rechnung_id}", timeout=30)
    for kunde_id in angelegt["kunden"]:
        s.delete(f"{BASE_URL}/api/customers/{kunde_id}", timeout=30)
    for nutzer_id in angelegt["nutzer"]:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


def _mitarbeiter(admin, rechte: dict) -> requests.Session:
    s, angelegt = admin
    email = f"umsatz-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Umsatz", "last_name": "Test", "permissions": rechte,
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt["nutzer"].append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m


def _kunde(admin) -> str:
    s, angelegt = admin
    zusatz = uuid.uuid4().hex[:6]
    r = s.post(f"{BASE_URL}/api/customers", timeout=30, json={
        "company": f"TEST_UmsatzRechte {zusatz}", "first_name": "Test", "last_name": zusatz,
        "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                            "postal_code": "10115", "city": "Berlin", "country": "DE"},
    })
    assert r.status_code == 200, r.text
    angelegt["kunden"].append(r.json()["id"])
    return r.json()["id"]


def _rechnung(admin, kunde: str) -> None:
    s, angelegt = admin
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde, "payment_terms": "net_30",
        "items": [{"article_name": "TEST_UmsatzRechte", "quantity": 1000,
                   "price_per_1000": 100, "total_price": 100, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    angelegt["rechnungen"].append(r.json()["id"])


@braucht_api
def test_nur_stammdaten_bekommt_403(admin):
    kunde = _kunde(admin)
    _rechnung(admin, kunde)
    m = _mitarbeiter(admin, {"can_view_master_data": True})
    assert m.get(f"{BASE_URL}/api/customers/{kunde}", timeout=30).status_code == 200
    for pfad in ENDPUNKTE:
        r = m.get(f"{BASE_URL}/api/customers/{kunde}/{pfad}", timeout=30)
        assert r.status_code == 403, f"{pfad}: {r.status_code} {r.text[:200]}"
    # Der Belegverlauf bleibt sichtbar, nur ohne Betraege.
    r = m.get(f"{BASE_URL}/api/customers/{kunde}/documents", timeout=30)
    assert r.status_code == 200, r.text
    belege = r.json()["documents"]
    assert belege and all(d["amount"] is None for d in belege), belege


@braucht_api
def test_mit_buchhaltung_geht_es(admin):
    kunde = _kunde(admin)
    m = _mitarbeiter(admin, {"can_view_master_data": True, "can_view_accounting": True})
    for pfad in ENDPUNKTE:
        r = m.get(f"{BASE_URL}/api/customers/{kunde}/{pfad}", timeout=30)
        assert r.status_code == 200, f"{pfad}: {r.status_code} {r.text[:200]}"
