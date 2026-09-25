"""
Einem geloeschten Zugang laesst sich kein Passwort mehr setzen (AUDIT.md #118).

Ein Mitarbeiter wird nie geloescht, sondern pseudonymisiert und gesperrt
(CLAUDE.md §5.12a). `PUT /users/{id}` lehnt das mit 409 ab,
`POST /users/{id}/set-password` nahm es an. Wirkungslos, weil `is_active`
false bleibt - aber ein Riegel, den ein Weg umgeht, ist keiner.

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


@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _mitarbeiter(admin):
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": f"weg-{uuid.uuid4().hex[:8]}@example.com", "password": "Start-" + uuid.uuid4().hex[:12],
        "first_name": "Weg", "last_name": "Test", "role": "employee"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_passwort_fuer_geloeschten_zugang_wird_abgelehnt(admin):
    nutzer_id = _mitarbeiter(admin)
    r = admin.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = admin.post(f"{BASE_URL}/api/users/{nutzer_id}/set-password", timeout=TIMEOUT,
                   json={"new_password": "Neu-" + uuid.uuid4().hex[:12]})
    assert r.status_code == 409, r.text
    assert "geloescht" in r.json()["detail"]


def test_passwort_fuer_aktiven_zugang_wie_bisher(admin):
    nutzer_id = _mitarbeiter(admin)
    try:
        r = admin.post(f"{BASE_URL}/api/users/{nutzer_id}/set-password", timeout=TIMEOUT,
                       json={"new_password": "Neu-" + uuid.uuid4().hex[:12]})
        assert r.status_code == 200, r.text
    finally:
        admin.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)
