"""
Die Kontosperre ist kein Aussperr-Werkzeug mehr (AUDIT.md #82).

Der Konto-Zaehler hing allein an der E-Mail-Adresse. Zehn falsche Passwoerter
von **irgendeiner** Adresse sperrten das Konto fuer alle, und nur eine
erfolgreiche Anmeldung raeumte die Sperre - genau die liess sie nicht zu. Auch
der Admin-Reset half nicht. Wer die Adresse des Admins kannte, hielt ihn mit
einem Skript draussen, ohne jedes Zugangsdatum.

Jetzt sperrt das Raten die Herkunft, von der geraten wird (Konto + IP);
verteiltes Raten faengt eine deutlich hoehere Grenze je Konto allein, und der
Admin-Reset raeumt beides.

Integrationstest gegen die laufende API. Die Herkunft kommt aus
`X-Forwarded-For` (`rate_limit.client_ip`); die Zaehler leben im
Serverprozess, jeder Test benutzt deshalb einen frischen Zugang und frische
Adressen.
"""
import os
import random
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
GRENZE_KONTO = int(os.environ.get("LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL") or 100)


def _ip() -> str:
    return "10.{}.{}.{}".format(*(random.randint(1, 254) for _ in range(3)))


def _login(email, passwort, ip):
    return requests.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                         json={"email": email, "password": passwort},
                         headers={"X-Forwarded-For": ip})


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def zugang(admin, request):
    email = f"sperre-{uuid.uuid4().hex[:8]}@example.com"
    passwort = f"Start-{uuid.uuid4().hex[:12]}"
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "role": "employee",
        "first_name": "Konto", "last_name": "Sperre"})
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    request.addfinalizer(lambda: admin.delete(f"{BASE_URL}/api/users/{uid}", timeout=TIMEOUT))
    return {"id": uid, "email": email, "passwort": passwort}


def _raten(email, ip, n):
    for i in range(n):
        r = _login(email, f"falsch-{i}", ip)
        assert r.status_code == 401, (i, r.status_code, r.text)


def test_raten_von_fremder_adresse_sperrt_den_nutzer_nicht_aus(zugang):
    """Der Kern des Befunds."""
    angreifer, buero = _ip(), _ip()
    _raten(zugang["email"], angreifer, GRENZE)

    assert _login(zugang["email"], "noch-falsch", angreifer).status_code == 429
    r = _login(zugang["email"], zugang["passwort"], buero)
    assert r.status_code == 200, r.text


def test_die_ratende_herkunft_bleibt_gesperrt(zugang):
    """Die eigentliche Verteidigung bleibt: von dort hilft auch das richtige
    Passwort nicht - sonst verriete die Antwort den Treffer."""
    angreifer = _ip()
    _raten(zugang["email"], angreifer, GRENZE)
    assert _login(zugang["email"], zugang["passwort"], angreifer).status_code == 429


def test_der_admin_reset_hebt_die_sperre_auf(admin, zugang):
    """Vorher blieb sie stehen: geraeumt wurde nur bei erfolgreicher Anmeldung."""
    ip = _ip()
    _raten(zugang["email"], ip, GRENZE)
    assert _login(zugang["email"], zugang["passwort"], ip).status_code == 429

    neu = f"Reset-{uuid.uuid4().hex[:12]}"
    r = admin.post(f"{BASE_URL}/api/users/{zugang['id']}/set-password",
                   json={"new_password": neu}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _login(zugang["email"], neu, ip).status_code == 200


def test_verteiltes_raten_sperrt_das_konto(admin, zugang):
    """Viele Herkuenfte mit je wenigen Versuchen laufen an den Paar-Zaehlern
    vorbei - dafuer die hohe Grenze je Konto allein. Auch hier raeumt der
    Admin-Reset."""
    je_ip = max(1, GRENZE // 2)
    geraten = 0
    while geraten < GRENZE_KONTO:
        n = min(je_ip, GRENZE_KONTO - geraten)
        _raten(zugang["email"], _ip(), n)
        geraten += n

    assert _login(zugang["email"], zugang["passwort"], _ip()).status_code == 429

    neu = f"Reset-{uuid.uuid4().hex[:12]}"
    admin.post(f"{BASE_URL}/api/users/{zugang['id']}/set-password",
               json={"new_password": neu}, timeout=TIMEOUT)
    assert _login(zugang["email"], neu, _ip()).status_code == 200
