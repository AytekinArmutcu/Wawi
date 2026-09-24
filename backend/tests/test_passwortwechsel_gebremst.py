"""
"Passwort aendern" ist gebremst wie der Login (AUDIT.md #81).

`change-password` prueft das aktuelle Passwort, hatte aber keine
Ratenbegrenzung. Wer ein Sitzungstoken hatte, riet das Passwort ungebremst
durch, setzte ein eigenes und machte aus einem 24-Stunden-Zugriff einen
dauerhaften - der Anmeldeschutz aus #23 war umgangen.

Integrationstest gegen die laufende API. Die Grenze ist die des Kontos
(`LOGIN_MAX_FAILURES_ACCOUNT`, Vorgabe 10 in 15 Minuten); der Zaehler lebt im
Serverprozess, jeder Test benutzt deshalb einen eigenen, frischen Zugang.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
GRENZE = int(os.environ.get("LOGIN_MAX_FAILURES_ACCOUNT") or 10)


def _anmelden(email, passwort) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def admin():
    return _anmelden(ADMIN["email"], ADMIN["password"])


@pytest.fixture
def zugang(admin, request):
    def neu():
        email = f"pwb-{uuid.uuid4().hex[:8]}@example.com"
        passwort = f"Start-{uuid.uuid4().hex[:12]}"
        r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
            "email": email, "password": passwort, "role": "employee",
            "first_name": "Passwort", "last_name": "Bremse"})
        assert r.status_code == 200, r.text
        uid = r.json()["id"]
        request.addfinalizer(lambda: admin.delete(f"{BASE_URL}/api/users/{uid}", timeout=TIMEOUT))
        return {"id": uid, "email": email, "passwort": passwort}
    return neu


def _wechseln(s, aktuell, neu=None):
    return s.post(f"{BASE_URL}/api/auth/change-password", timeout=TIMEOUT, json={
        "current_password": aktuell, "new_password": neu or f"Neu-{uuid.uuid4().hex[:12]}"})


def test_raten_wird_nach_der_grenze_gesperrt(zugang):
    """Der Kern des Befunds: vorher ging jeder Versuch durch."""
    z = zugang()
    s = _anmelden(z["email"], z["passwort"])
    for i in range(GRENZE):
        r = _wechseln(s, f"falsch-{i}")
        assert r.status_code == 400, (i, r.text)

    r = _wechseln(s, "noch-einer-falsch")
    assert r.status_code == 429, r.text
    assert int(r.headers["Retry-After"]) > 0
    assert "Passwortwechsel" in r.json()["detail"]


def test_waehrend_der_sperre_hilft_auch_das_richtige_passwort_nicht(zugang):
    """Sonst verriete die Antwort, wann geraten wurde - die Sperre gilt vor
    der Pruefung."""
    z = zugang()
    s = _anmelden(z["email"], z["passwort"])
    for i in range(GRENZE):
        _wechseln(s, f"falsch-{i}")
    assert _wechseln(s, z["passwort"]).status_code == 429
    # und das Passwort ist unveraendert
    _anmelden(z["email"], z["passwort"])


def test_die_anmeldung_bleibt_frei(zugang):
    """Eigener Zaehler: wer mit einem gestohlenen Token raet, sperrt den echten
    Nutzer nicht aus der Anmeldung aus (vgl. AUDIT.md #82)."""
    z = zugang()
    s = _anmelden(z["email"], z["passwort"])
    for i in range(GRENZE + 1):
        _wechseln(s, f"falsch-{i}")
    _anmelden(z["email"], z["passwort"])


def test_andere_nutzer_sind_nicht_betroffen(zugang):
    a, b = zugang(), zugang()
    sa = _anmelden(a["email"], a["passwort"])
    for i in range(GRENZE + 1):
        _wechseln(sa, f"falsch-{i}")
    sb = _anmelden(b["email"], b["passwort"])
    assert _wechseln(sb, "falsch").status_code == 400


def test_ein_erfolg_raeumt_den_zaehler(zugang):
    """Vertipper vor dem richtigen Passwort sollen sich nicht ansammeln."""
    z = zugang()
    s = _anmelden(z["email"], z["passwort"])
    for i in range(GRENZE - 1):
        assert _wechseln(s, f"falsch-{i}").status_code == 400
    neu = f"Neu-{uuid.uuid4().hex[:12]}"
    r = _wechseln(s, z["passwort"], neu)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    for i in range(GRENZE - 1):
        assert _wechseln(s, f"wieder-falsch-{i}").status_code == 400, i
