"""
Registrierung ist Admins vorbehalten (AUDIT.md #1).

Bis 2026-09-09 war `POST /api/auth/register` unauthentifiziert und uebernahm
`role` aus dem Request. Ein einziger Aufruf mit `{"role": "admin"}` genuegte
damit fuer Vollzugriff — auf einem Server unter oeffentlicher Domain der
kuerzeste Weg zur Uebernahme.

Geprueft wird:
  1. ohne Token          -> 401
  2. mit Mitarbeiter-Token -> 403 (auch und gerade fuer `role: admin`)
  3. Admin + zu kurzes Passwort -> 422
  4. Admin + gueltige Daten     -> 200/201

Der in (4) angelegte Nutzer wird wieder geloescht; (2) braucht einen
Mitarbeiter, der ebenfalls angelegt und aufgeraeumt wird.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 20
#: Muss zu backend/routes/auth.py::MIN_PASSWORD_LENGTH passen.
VALID_PASSWORD = "register-test-pw-2026"
SHORT_PASSWORD = "kurz123"


def _token(email, password):
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": email, "password": password}, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen fuer {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


def _headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _new_email(prefix):
    return f"TEST_{prefix}_{uuid.uuid4().hex[:8]}@test.de"


@pytest.fixture(scope="module")
def admin_token():
    return _token(**ADMIN_CREDS)


@pytest.fixture(scope="module")
def created_user_ids():
    """Sammelt angelegte Nutzer und raeumt sie am Ende des Moduls ab."""
    ids = []
    yield ids
    token = _token(**ADMIN_CREDS)
    for user_id in ids:
        requests.delete(f"{BASE_URL}/api/users/{user_id}",
                        headers=_headers(token), timeout=TIMEOUT)


@pytest.fixture(scope="module")
def employee_token(admin_token, created_user_ids):
    email = _new_email("emp")
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        headers=_headers(admin_token),
        json={"email": email, "password": VALID_PASSWORD, "role": "employee",
              "first_name": "Register", "last_name": "Tester"},
        timeout=TIMEOUT,
    )
    assert r.status_code in (200, 201), f"Mitarbeiter anlegen fehlgeschlagen: {r.text}"
    created_user_ids.append(r.json()["id"])
    return _token(email, VALID_PASSWORD)


def test_register_ohne_token_ist_401():
    """Der Kern des Befunds: ohne Anmeldung geht gar nichts mehr."""
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        json={"email": _new_email("anon"), "password": VALID_PASSWORD, "role": "admin"},
        timeout=TIMEOUT,
    )
    assert r.status_code == 401, f"erwartet 401, war {r.status_code}: {r.text}"


def test_register_als_mitarbeiter_ist_403(employee_token):
    """Ein Mitarbeiter darf sich keinen Admin danebenstellen."""
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        headers=_headers(employee_token),
        json={"email": _new_email("esc"), "password": VALID_PASSWORD, "role": "admin"},
        timeout=TIMEOUT,
    )
    assert r.status_code == 403, f"erwartet 403, war {r.status_code}: {r.text}"


def test_register_mit_kurzem_passwort_ist_422(admin_token):
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        headers=_headers(admin_token),
        json={"email": _new_email("short"), "password": SHORT_PASSWORD, "role": "employee"},
        timeout=TIMEOUT,
    )
    assert r.status_code == 422, f"erwartet 422, war {r.status_code}: {r.text}"


def test_register_als_admin_legt_an(admin_token, created_user_ids):
    email = _new_email("ok")
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        headers=_headers(admin_token),
        json={"email": email, "password": VALID_PASSWORD, "role": "employee",
              "first_name": "Neuer", "last_name": "Mitarbeiter"},
        timeout=TIMEOUT,
    )
    assert r.status_code in (200, 201), f"erwartet 200/201, war {r.status_code}: {r.text}"
    body = r.json()
    created_user_ids.append(body["id"])
    assert body["email"] == email
    assert body["role"] == "employee"
    assert "password_hash" not in body
    # Der neue Zugang funktioniert auch wirklich.
    assert _token(email, VALID_PASSWORD)
