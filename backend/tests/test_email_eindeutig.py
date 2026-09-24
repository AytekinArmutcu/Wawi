"""
Je E-Mail-Adresse genau ein Zugang (AUDIT.md #101).

`PUT /users/{id}` pruefte die Adresse nicht, die Registrierung nur exakt, und
es gab keinen Index auf `users.email`. Ein Admin konnte damit einem Zugang
die Adresse eines anderen geben - oder `Chef@firma.de` neben
`chef@firma.de` anlegen -, und der Login nahm danach das erstbeste Konto.

Integrationstests gegen die laufende API; aufgeraeumt wird direkt in der
Datenbank ueber die Laufmarke in der Adresse (Mitarbeiter werden ueber die
API nie geloescht, nur pseudonymisiert).
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30
MARKE = f"t101-{uuid.uuid4().hex[:8]}"
PASSWORT = "Eindeutig-101-Passwort"

pytestmark = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


def _adresse(name):
    return f"{name}-{MARKE}@example.com"


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    yield s
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        client[os.environ.get("DB_NAME", "business_central")].users.delete_many(
            {"email": {"$regex": MARKE}})
        client.close()
    except Exception:  # pragma: no cover
        pass


def _anlegen(admin, adresse):
    return admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": adresse, "password": PASSWORT, "first_name": "Test", "last_name": "101",
        "role": "employee"})


def test_bearbeiten_auf_eine_vergebene_adresse(admin):
    """Der Kern des Befunds."""
    a = _anlegen(admin, _adresse("anna"))
    b = _anlegen(admin, _adresse("bert"))
    assert a.status_code == 200 and b.status_code == 200, (a.text, b.text)
    r = admin.put(f"{BASE_URL}/api/users/{b.json()['id']}", timeout=TIMEOUT,
                  json={"email": _adresse("anna")})
    assert r.status_code == 409, r.text
    assert admin.get(f"{BASE_URL}/api/users/{b.json()['id']}",
                     timeout=TIMEOUT).json()["email"] == _adresse("bert")


def test_bearbeiten_mit_anderer_schreibweise(admin):
    c = _anlegen(admin, _adresse("carla"))
    d = _anlegen(admin, _adresse("dora"))
    r = admin.put(f"{BASE_URL}/api/users/{d.json()['id']}", timeout=TIMEOUT,
                  json={"email": _adresse("CARLA")})
    assert r.status_code == 409, r.text
    assert c.status_code == 200


def test_eigene_adresse_behalten_geht(admin):
    """Der Zugang selbst zaehlt nicht als Konflikt - sonst liesse sich nichts
    mehr speichern, sobald das Formular die Adresse mitschickt."""
    e = _anlegen(admin, _adresse("emil"))
    r = admin.put(f"{BASE_URL}/api/users/{e.json()['id']}", timeout=TIMEOUT,
                  json={"email": _adresse("emil"), "first_name": "Emil"})
    assert r.status_code == 200, r.text
    # Und die eigene Adresse in anderer Schreibweise ebenso.
    r = admin.put(f"{BASE_URL}/api/users/{e.json()['id']}", timeout=TIMEOUT,
                  json={"email": _adresse("Emil")})
    assert r.status_code == 200, r.text


def test_registrieren_mit_anderer_schreibweise(admin):
    assert _anlegen(admin, _adresse("frieda")).status_code == 200
    r = _anlegen(admin, _adresse("FRIEDA"))
    assert r.status_code == 400, r.text


def test_gleichzeitig_registrieren_ergibt_ein_konto(admin):
    """Die Pruefung allein saehe zwei gleichzeitige Anlagen nicht - der Index schon."""
    adresse = _adresse("gleichzeitig")
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(lambda _: _anlegen(admin, adresse).status_code, range(6)))
    assert codes.count(200) == 1, codes


def test_index_steht():
    try:
        from pymongo import MongoClient
    except ImportError:  # pragma: no cover
        pytest.skip("pymongo fehlt")
    client = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"),
                         serverSelectionTimeoutMS=3000)
    try:
        info = client[os.environ.get("DB_NAME", "business_central")].users.index_information()
    finally:
        client.close()
    assert "user_email" in info, sorted(info)
    assert info["user_email"].get("unique") is True
    assert info["user_email"]["collation"]["strength"] == 2
