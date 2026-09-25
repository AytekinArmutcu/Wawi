"""
Eine neue Lieferadresse laeuft durch ein Modell (AUDIT.md #127).

`POST /customers/{id}/delivery-addresses` nahm ein freies Objekt und schrieb
`address.get("street", "")` in den Kundensatz - ein mitgeschicktes `null`
blieb `null`. `Address.street` ist aber `str`, und die Detailseite des Kunden
(`response_model=Customer`) scheiterte danach dauerhaft mit 500.

Integrationstest gegen die laufende API.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30

GUELTIG = {"name": "Wareneingang", "company": "LA-Test GmbH", "street": "Hafenstr. 1",
           "postal_code": "20457", "city": "Hamburg", "country": "Deutschland",
           "additional_info": ""}


@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def kunde(admin):
    r = admin.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"LA-Test {uuid.uuid4().hex[:6]}", "first_name": "La", "last_name": "Test",
        "email": "la-test@example.com",
    })
    assert r.status_code in (200, 201), r.text
    kunde_id = r.json()["id"]
    yield kunde_id
    admin.delete(f"{BASE_URL}/api/customers/{kunde_id}", timeout=TIMEOUT)


def _anlegen(admin, kunde_id, daten):
    return admin.post(f"{BASE_URL}/api/customers/{kunde_id}/delivery-addresses",
                      json=daten, timeout=TIMEOUT)


@pytest.mark.parametrize("feld, wert", [
    ("street", None), ("city", None), ("postal_code", None),
    ("street", "   "), ("country", None),
])
def test_unvollstaendige_adresse_wird_abgelehnt(admin, kunde, feld, wert):
    r = _anlegen(admin, kunde, {**GUELTIG, feld: wert})
    assert r.status_code == 422, r.text
    # Der Kunde bleibt lesbar - das war der eigentliche Schaden.
    assert admin.get(f"{BASE_URL}/api/customers/{kunde}", timeout=TIMEOUT).status_code == 200


def test_gueltige_adresse_wie_bisher(admin, kunde):
    r = _anlegen(admin, kunde, GUELTIG)
    assert r.status_code == 200, r.text
    neu = r.json()
    assert neu["id"] and neu["address_type"] == "delivery" and neu["is_default"] is False
    assert neu["city"] == "Hamburg"
    gelesen = admin.get(f"{BASE_URL}/api/customers/{kunde}", timeout=TIMEOUT)
    assert gelesen.status_code == 200
    assert [a["id"] for a in gelesen.json()["delivery_addresses"]] == [neu["id"]]


def test_fremde_felder_setzen_nichts(admin, kunde):
    """`address_type`, `id` und `is_default` bestimmt der Server."""
    r = _anlegen(admin, kunde, {**GUELTIG, "id": "fest", "address_type": "billing",
                                "is_default": True})
    assert r.status_code == 200, r.text
    assert r.json()["id"] != "fest"
    assert r.json()["address_type"] == "delivery" and r.json()["is_default"] is False
